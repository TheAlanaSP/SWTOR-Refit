"""Jetpack guides and bone-space GR2 transfer between fitted outfit copies."""

import json
import math
import uuid
from functools import lru_cache

import bpy
import numpy as np
from mathutils import Matrix

from ..core import selection
from ..core.paths import ATTACHMENT_DATA
from ..core.transforms import (
    decode_matrix,
    encode_matrix,
    import_frame,
    validate_record,
)
from ..ui import icons
from . import editor as edit

# the game still wants left and right even on a pack with a single outlet like havoc
PRIMARY = ("vfx_jetpackthrust_left", "vfx_jetpackthrust_right")
SECONDARY = tuple(n + "_secondary" for n in PRIMARY)
NAMES = PRIMARY + SECONDARY
LABELS = ("Left", "Right", "Left secondary", "Right secondary")
# chest 2 is just a starting point, we can put these on the feet
# or any other bone on the chosen body
DEFAULT_BONE = "Chest2"
LAYOUTS = (
    ("SINGLE", "Single", "One guide shared by both primary attachment records"),
    ("DUAL", "Dual", "Separate left and right guides"),
    ("QUAD", "Quad", "Two primary and two secondary guides"),
)
GUIDES = {"SINGLE": PRIMARY[:1], "DUAL": PRIMARY, "QUAD": NAMES}
# older sessions used the number of guides so keep those working if we reopen a blend mid edit
GUIDES.update(TWO=PRIMARY, FOUR=NAMES)


def detect_layout(records):
    jets = {r["name"].casefold(): r for r in records}
    if any(n in jets for n in SECONDARY):
        return "QUAD"
    left, right = (jets.get(n) for n in PRIMARY)
    if left and right and left["bone"] == right["bone"]:
        # allow for a bit of rounding when checking if both thrusters are sat on top of each other
        a, b = (decode_matrix(r["matrix"]) for r in (left, right))
        if (a.translation - b.translation).length <= 0.00002 and np.max(
            np.abs(np.array(a.to_3x3()) - np.array(b.to_3x3()))
        ) < 0.002:
            return "SINGLE"
    return "DUAL"


def chosen_layout(s, owner, records):
    # only remember the layout for the mesh we picked it on,
    # otherwise we'd carry it over to the next outfit
    return s.jet_layout if owner and s.jet_layout_owner == owner else detect_layout(records)


class SWT_OT_jet_layout(bpy.types.Operator):
    bl_idname = "swt.jet_layout"
    bl_label = "Choose Thruster Layout"
    layout_id: bpy.props.EnumProperty(items=LAYOUTS)

    @classmethod
    def poll(cls, context):
        obj = selection.single(context)
        return bool(obj and obj.type == "MESH" and not context.scene.swt_toolbox.session_id)

    def execute(self, context):
        s = context.scene.swt_toolbox
        s.jet_layout_owner = selection.single(context)
        s.jet_layout = self.layout_id
        return {"FINISHED"}


class SWT_JetBone(bpy.types.PropertyGroup):
    """Named entry for the current body's searchable rest bones."""

    name: bpy.props.StringProperty()


@lru_cache(maxsize=1)
# jetpack.json has the rest bones for each body type and the model we use for the guide
def references():
    return json.loads((ATTACHMENT_DATA / "jetpack.json").read_text(encoding="utf8"))


def rest(tag, bone):
    values = references()[tag].get(bone)
    if values is None:
        raise ValueError(f"{tag} has no reference frame for {bone}.")
    return decode_matrix(values)


def preview_frame(settings, bone):
    # the reference bones already have the import rotation applied
    # so don't give them another quarter turn
    owner = settings.session_owner
    world = owner.matrix_world
    rotation = world.to_quaternion().to_matrix().to_4x4()
    if "import_axis_conversion" in owner:
        rotation = rotation @ import_frame(owner) @ Matrix.Rotation(-math.pi / 2, 4, "X")
    return (
        Matrix.Translation(world.translation)
        @ rotation
        @ Matrix.Scale(settings.session_unit_scale, 4)
        @ rest(settings.session_preset, bone)
    )


def starter(name, tag):
    # the exhaust points along local +y in the gr2 so turn the
    # starter guides to match the reference packs
    side = 1 if "left" in name else -1
    secondary = name in SECONDARY
    height = rest(tag, DEFAULT_BONE).translation.z
    local = Matrix.Rotation(math.pi / 2, 4, "Z")
    local.translation = (
        -0.15 * height,
        -0.12 * height,
        side * (0.075 if secondary else 0.042) * height,
    )
    return dict(name=name, bone=DEFAULT_BONE, matrix=encode_matrix(local))


def guide_curve(settings):
    # use the edges of the model to draw a wire guide we can select
    # keeping it as a curve also stops the gr2 exporter picking it up as another outfit mesh
    data = references()["guide"]
    curve = bpy.data.curves.new("Jetpack thrust guide", "CURVE")
    curve[edit.TAG] = settings.session_id
    curve.dimensions = "3D"
    edges = set()
    for face in data["faces"]:
        for a, b in zip(face, face[1:] + face[:1]):
            edges.add(tuple(sorted((a, b))))
    for pair in sorted(edges):
        line = curve.splines.new("POLY")
        line.points.add(1)
        for p, i in zip(line.points, pair):
            x, y, z = data["vertices"][i]
            # flipping the preview here leaves the attachment data alone
            p.co = (x, y, z, 1.0) if settings.jet_raw else (x, -y, -z, 1.0)
    return curve


def begin(context):
    s = context.scene.swt_toolbox
    owner = selection.single(context)
    tag = s.body_type
    if not owner or tag == "AUTO":
        raise ValueError("Select one outfit mesh and choose its body type.")
    records = edit.read_records(owner)
    existing = {}
    for record in records:
        key = record["name"].casefold()
        if key in NAMES:
            if key in existing:
                raise ValueError(f"Duplicate attachment {key}. Resolve it before editing.")
            existing[key] = record
    layout = chosen_layout(s, owner, records)
    names = GUIDES[layout]
    if layout == "SINGLE":
        left, right = (existing.get(n) for n in PRIMARY)
        shared = dict(left or right or starter(PRIMARY[0], tag), name=PRIMARY[0])
        local = decode_matrix(shared["matrix"])
        if left and right:
            # get both points relative to the left one's bone before finding
            # the middle as they can have different parents
            other = (
                rest(tag, left["bone"]).inverted()
                @ rest(tag, right["bone"])
                @ decode_matrix(right["matrix"])
            )
            local.translation = local.translation.lerp(other.translation, 0.5)
        elif not left and not right:
            local.translation = (local.translation.x, local.translation.y, 0)
        shared["matrix"] = encode_matrix(local)
        existing[PRIMARY[0]] = shared
    if s.session_id or not owner.is_editable:
        raise ValueError("Select an editable outfit mesh and finish any active session.")
    s.session_id = uuid.uuid4().hex
    try:
        s.session_kind = "JETPACK"
        s.session_owner = owner
        s.session_mode = layout
        s.session_preset = tag
        # the bone picker only needs the names, we can position the
        # guides without adding a skeleton to the scene
        s.jet_bones.clear()
        for bone in references()[tag]:
            s.jet_bones.add().name = bone
        s.session_snapshot = json.dumps(owner.get(edit.PROPERTY))
        s.session_unit_scale = s.fit_scale
        collection = bpy.data.collections.new("Jetpack positioning")
        s.session_collection = collection
        context.scene.collection.children.link(collection)
        curve = guide_curve(s)
        for i, name in enumerate(names):
            record = existing.get(name) or starter(name, tag)
            ob = edit.make_handle(s, record, i, data=curve)
            if layout == "SINGLE":
                ob.name = "Shared jetpack thrust"
            ob.hide_render = True
            ob.show_name = True
            ob.show_in_front = True
            ob.display_type = "WIRE"
            ob.lock_scale = (True, True, True)
        context.view_layer.update()
        edit.select_only(context, edit.session_handles(s)[0])
    except Exception:
        edit.clear_session(s)
        raise


def merge(settings, edited):
    names = GUIDES[settings.session_mode]
    by_name = {r["name"].casefold(): r for r in edited}
    if len(edited) != len(names) or set(by_name) != set(names):
        raise ValueError("Missing or duplicate thruster guide. Cancel and reopen the editor.")
    original = edit.read_records(settings.session_owner)
    # one guide in blender still needs to give us two identical placements in game
    if settings.session_mode == "SINGLE":
        shared = edited[0]
        for name in PRIMARY:
            prior = next((r for r in original if r["name"].casefold() == name), {})
            by_name[name] = dict(prior, name=name, bone=shared["bone"], matrix=shared["matrix"])
    # overwrite replaces the whole attachment list including any unrelated effects
    if settings.jet_overwrite:
        return [by_name[name] for name in NAMES if name in by_name]
    # add mode updates matching names in place so we never end up with two left thrusters
    result = [by_name.pop(r["name"].casefold(), r) for r in original]
    result.extend(by_name[n] for n in NAMES if n in by_name)
    return result


def follow_surface(position, source, target):
    # the vertex order stays the same on the copy so we can see how
    # the casing around the nozzle moved
    # use that movement and rotation for the effect without stretching it along with the armour
    d2 = ((source - position) ** 2).sum(axis=1)
    count = min(48, len(d2))
    ids = np.argpartition(d2, count - 1)[:count]
    a, b = source[ids], target[ids]
    w = 1 / (d2[ids] + max(float(d2[ids].max()) * 0.1, 1e-16))
    w /= w.sum()
    p, q = w @ a, w @ b
    u, singular, vt = np.linalg.svd(((a - p) * w[:, None]).T @ (b - q))
    # keep the exhaust from getting mirrored when we work out the rotation
    if np.linalg.det(u @ vt) < 0:
        u[:, -1] *= -1
    rot = (u @ vt).T if singular[1] > 1e-14 else np.eye(3)
    motion = Matrix(rot.tolist()).to_4x4()
    # if we lined the effect up exactly with a vertex keep it on that vertex after the refit
    nearest = int(d2.argmin())
    if d2[nearest] < 1e-12:
        motion.translation = target[nearest] - rot @ source[nearest]
    else:
        motion.translation = q - rot @ p
    return motion


def retarget(obj, duplicate, coords, src, dst, scale):
    """Move thrusters with the fitted surface and preserve unrelated records."""
    raw = obj.get(edit.PROPERTY)
    if not isinstance(raw, str) or "vfx_jetpackthrust_" not in raw.lower():
        return 0
    records = edit.read_records(obj)
    jets = [r for r in records if r["name"].casefold() in NAMES]
    if not jets:
        return 0
    world_matrix = np.array(obj.matrix_world)
    vertices = np.empty(len(obj.data.vertices) * 3, dtype="f")
    obj.data.vertices.foreach_get("co", vertices)
    source_points, fitted_points = [
        (v.reshape(-1, 3) @ world_matrix[:3, :3].T + world_matrix[:3, 3]) / scale
        for v in (vertices, coords)
    ]
    for record in jets:
        bone = record["bone"]
        local = decode_matrix(record["matrix"])
        # go from the original bone out to the outfit, follow the refit
        # and then get the offset from the new bone
        point = rest(src, bone) @ local
        motion = follow_surface(np.array(point.translation), source_points, fitted_points)
        fitted = rest(dst, bone).inverted() @ motion @ point
        # a point snapped to the bone should stay snapped even if the mesh moves away from it
        if local.translation.length < 1e-7:
            fitted.translation = (0, 0, 0)
        record["matrix"] = encode_matrix(fitted)
        validate_record(record)
    duplicate[edit.PROPERTY] = json.dumps(records, allow_nan=False)
    return len(jets)


class SWT_OT_jetpack(bpy.types.Operator):
    bl_idname = "swt.jetpack"
    bl_label = "Position Thrusters"
    bl_description = "Preview existing thrusters and add missing points on the active outfit mesh"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def description(cls, context, properties):
        if not cls.poll(context):
            return "Select a body type and make one editable mesh active in Object Mode."
        return cls.bl_description

    @classmethod
    def poll(cls, context):
        o = selection.single(context)
        return bool(
            context.mode == "OBJECT"
            and o
            and o == context.active_object
            and o.is_editable
            and not context.scene.swt_toolbox.session_id
            and context.scene.swt_toolbox.body_type != "AUTO"
        )

    def execute(self, context):
        try:
            begin(context)
        except (RuntimeError, KeyError, ValueError, TypeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class SWT_OT_select_thruster(bpy.types.Operator):
    bl_idname = "swt.select_thruster"
    bl_label = "Select Thruster"
    index: bpy.props.IntProperty()
    both: bpy.props.BoolProperty(default=False)

    def execute(self, context):
        s = context.scene.swt_toolbox
        if s.session_kind != "JETPACK":
            return {"CANCELLED"}
        handles = {h.get(edit.ORDER): h for h in edit.session_handles(s)}
        # both starts on the left of whichever pair we clicked so we can move
        # the secondary thrusters together without touching the primary ones
        indices = (self.index, self.index + 1) if self.both else (self.index,)
        if any(
            i not in handles or handles[i].name not in context.view_layer.objects for i in indices
        ):
            return {"CANCELLED"}
        edit.select_only(context, handles[self.index])
        if self.both:
            handles[self.index + 1].select_set(True)
        return {"FINISHED"}


class SWT_OT_snap_thruster(bpy.types.Operator):
    bl_idname = "swt.snap_thruster"
    bl_label = "Snap Thruster"
    bl_description = (
        "Move the selected guide to the bone origin and keep its current world direction"
    )
    bl_options = {"UNDO"}
    heel: bpy.props.BoolProperty(default=False)

    @classmethod
    def poll(cls, context):
        s = context.scene.swt_toolbox
        return (
            context.mode == "OBJECT"
            and s.session_kind == "JETPACK"
            and s.session_owner is not None
            and edit.is_handle(s, context.active_object)
        )

    def execute(self, context):
        s = context.scene.swt_toolbox
        ob = context.active_object
        bone = ob.swt_handle_bone
        if self.heel:
            side = "left" if "left" in ob.swt_handle_name.casefold() else "right"
            bone = "vfx_jetpack_heel_" + side
        if bone not in s.jet_bones or ob.parent != s.session_owner:
            self.report({"ERROR"}, "Choose a valid bone and keep the original parent.")
            return {"CANCELLED"}
        # keep the angle we set on the guide and just move its origin onto the bone
        basis = ob.matrix_basis.copy()
        parent = ob.parent.matrix_world @ ob.matrix_parent_inverse
        basis.translation = parent.inverted() @ preview_frame(s, bone).translation
        ob.swt_handle_bone = bone
        ob[edit.FRAME_BONE] = bone
        ob.matrix_basis = basis
        return {"FINISHED"}


def draw(box, context, s):
    if s.session_kind == "JETPACK":
        handles = edit.session_handles(s)
        chosen = {h.get(edit.ORDER) for h in handles if h.select_get()}
        count = len(GUIDES[s.session_mode])
        for i in range(0, count, 2):
            if count == 4:
                box.label(text="Secondary" if i else "Primary")
            row = box.row(align=True)
            if count == 1:
                row.operator(
                    "swt.select_thruster", text="Shared · Left + Right", depress=0 in chosen
                ).index = 0
                break
            for label, index, both in (
                ("Left", i, False),
                ("Both", i, True),
                ("Right", i + 1, False),
            ):
                selected = chosen == ({i, i + 1} if both else {index})
                op = row.operator("swt.select_thruster", text=label, depress=selected)
                op.index, op.both = index, both
        # for both we move the guides together but keep their bone pickers separate
        for handle in handles:
            if handle.get(edit.ORDER) in chosen:
                box.label(text=handle.swt_handle_name if count > 1 else "Both primary thrusters")
                box.prop_search(
                    handle, "swt_handle_bone", s, "jet_bones", text="Parent Bone", icon="BONE_DATA"
                )
        box.label(text="G to move · R to rotate", icon="INFO")
        if s.jet_overwrite and s.session_owner and edit.PROPERTY in s.session_owner:
            box.label(text="Replaces all attachment records.", icon="ERROR")
        box.prop(s, "jet_overwrite")
        row = box.row()
        row.operator_context = "INVOKE_DEFAULT"
        row.operator("swt.apply_attachments", icon="CHECKMARK")
        box.operator("swt.cancel_attachments", icon="X")
        return

    owner = selection.single(context)
    if owner:
        try:
            records = edit.read_records(owner)
        except (ValueError, TypeError):
            records = []
        layout_id = chosen_layout(s, owner, records)
        row = box.row(align=True)
        for key, label, _ in LAYOUTS:
            row.operator("swt.jet_layout", text=label, depress=key == layout_id).layout_id = key
        if layout_id == "SINGLE":
            box.label(text="One guide · Both primary records")
    box.operator("swt.jetpack", **icons.icon_kwargs("thrusters", "ORIENTATION_LOCAL"))
