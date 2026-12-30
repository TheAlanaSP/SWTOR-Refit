"""Attachment editing. Changes are written to GR2 metadata only on Apply."""

import json
import uuid

import bpy
from mathutils import Matrix, Vector

from .. import ADDON_ID
from ..core import selection, skeleton
from ..core.transforms import (
    decode_matrix,
    encode_matrix,
    import_frame,
    matrix_close,
    validate_record,
)
from . import presets

# only the attachment records go back on the mesh, the rest of
# these keys belong to the temporary handles
PROPERTY = "gr2_attachment_bones"
TAG = "_swt_edit_session"
RECORD = "_swt_edit_record"
ORDER = "_swt_edit_order"
BASELINE = "_swt_edit_initial_basis"
FRAME_BONE = "_swt_edit_frame_bone"


def read_records(owner):
    if PROPERTY not in owner:
        return []
    raw = owner[PROPERTY]
    if not isinstance(raw, str):
        raise ValueError("Attachment data must be a JSON string.")
    records = json.loads(raw)
    if not isinstance(records, list):
        raise ValueError("Attachment data must be a list.")
    for record in records:
        validate_record(record)
    return records


def has_records(owner):
    try:
        return bool(owner and PROPERTY in owner and read_records(owner))
    except (ValueError, TypeError):
        return False


def session_handles(settings):
    if not settings.session_id:
        return []
    # use the order we loaded them in as blender can rename the empties or sort them differently
    return sorted(
        (obj for obj in bpy.data.objects if obj.get(TAG) == settings.session_id),
        key=lambda obj: obj.get(ORDER, 0),
    )


def select_only(context, obj):
    for selected in context.selected_objects:
        selected.select_set(False)
    if obj and obj.name in context.view_layer.objects:
        obj.select_set(True)
        context.view_layer.objects.active = obj


def is_handle(settings, obj):
    return bool(obj and settings.session_id and obj.get(TAG) == settings.session_id)


def update_name(obj, context):
    if obj.get(TAG) and obj.swt_handle_name:
        obj.name = obj.swt_handle_name


def update_bone(obj, context):
    """Move a handle with its new parent, keeping its GR2-local matrix."""
    if not context or not context.scene or BASELINE not in obj:
        return
    settings = context.scene.swt_toolbox
    if not is_handle(settings, obj) or settings.session_kind not in {"CREATURE", "JETPACK"}:
        return
    old = obj.get(FRAME_BONE, json.loads(obj[RECORD])["bone"].strip())
    new = obj.swt_handle_bone.strip()
    if old == new:
        return
    try:
        parent = session_parent(settings)
        if not parent or obj.parent != parent:
            return
        # work out where the point sits relative to the old bone first
        # then use that same offset and rotation on the new one so
        # correcting a bad parent moves the effect
        parent_world = parent.matrix_world @ obj.matrix_parent_inverse
        local = record_frame(settings, old).inverted() @ parent_world @ obj.matrix_basis
        basis = parent_world.inverted() @ record_frame(settings, new) @ local
        if not matrix_close(basis, Matrix.LocRotScale(*basis.decompose())):
            return
        obj.matrix_basis = basis
        obj[FRAME_BONE] = new
    except (ValueError, TypeError, RuntimeError, KeyError):
        # keep the last working position and let apply tell us if the bone still needs fixing
        return


def display_size(owner):
    if owner and owner.type == "MESH" and owner.data.vertices:
        corners = [Vector(corner) for corner in owner.bound_box]
        return max(0.001, (corners[6] - corners[0]).length * 0.025)
    return 0.025


def display_preferences():
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None


def style_handle(handle, settings, prefs):
    # change how big the empty looks without scaling the actual effect
    base = display_size(settings.session_owner) / settings.session_unit_scale
    handle.empty_display_type = prefs.handle_shape if prefs else "PLAIN_AXES"
    handle.empty_display_size = base * (prefs.handle_size if prefs else 1.0)
    handle.show_name = prefs.handle_names if prefs else True
    handle.show_in_front = prefs.handle_front if prefs else True


def refresh_display(prefs, context):
    for scene in bpy.data.scenes:
        settings = getattr(scene, "swt_toolbox", None)
        if settings and settings.session_id and settings.session_collection:
            for handle in settings.session_collection.objects:
                if is_handle(settings, handle) and handle.type == "EMPTY":
                    style_handle(handle, settings, prefs)


class SWT_Preferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID
    handle_shape: bpy.props.EnumProperty(
        name="Shape",
        default="PLAIN_AXES",
        update=refresh_display,
        items=[
            (key, label, "")
            for key, label in (
                ("PLAIN_AXES", "Plain Axes"),
                ("ARROWS", "Arrows"),
                ("SINGLE_ARROW", "Single Arrow"),
                ("CIRCLE", "Circle"),
                ("SPHERE", "Sphere"),
                ("CUBE", "Cube"),
                ("CONE", "Cone"),
            )
        ],
    )
    handle_size: bpy.props.FloatProperty(
        name="Size",
        default=1.0,
        min=0.01,
        soft_min=0.1,
        soft_max=4.0,
        description="Multiplier for the automatic handle size. Only affects the viewport",
        update=refresh_display,
    )
    handle_names: bpy.props.BoolProperty(name="Show names", default=True, update=refresh_display)
    handle_front: bpy.props.BoolProperty(name="In front", default=True, update=refresh_display)


def frame(owner):
    result = owner.matrix_world @ import_frame(owner)
    if abs(result.determinant()) < 1e-12:
        raise ValueError("The mesh has a singular transform.")
    return result


def session_parent(settings):
    return settings.session_rig if settings.session_kind == "CREATURE" else settings.session_owner


# we can use the mesh origin for weapons, creatures and jetpacks
# need the rest position of the chosen bone
def record_frame(settings, bone):
    if settings.session_kind == "JETPACK":
        from .jetpack import preview_frame

        return preview_frame(settings, bone)
    if settings.session_kind == "CREATURE":
        frame_bone, _ = skeleton.attachment_bone(settings.session_rig, bone)
        return skeleton.bone_frame(settings.session_rig, frame_bone, settings.session_unit_scale)
    return frame(settings.session_owner)


def make_handle(settings, record, index, local=None, data=None):
    validate_record(record)
    if local is not None:
        record = {**record, "matrix": encode_matrix(local)}
    parent = session_parent(settings)
    world = record_frame(settings, record["bone"]) @ decode_matrix(record["matrix"])
    if not parent or abs(parent.matrix_world.determinant()) < 1e-12:
        raise ValueError("The attachment parent has a singular transform.")
    ob = bpy.data.objects.new(record["name"] or "Attachment", data)
    settings.session_collection.objects.link(ob)
    ob[TAG] = settings.session_id
    ob[RECORD] = json.dumps(record, allow_nan=False)
    ob[ORDER] = index
    ob.swt_handle_name = record["name"]
    ob.swt_handle_bone = record["bone"]
    if data is None:
        style_handle(ob, settings, display_preferences())
    ob.parent = parent
    ob.matrix_parent_inverse = Matrix.Identity(4)
    # keep a copy of the starting transform so we can tell if someone only changed the name
    ob.matrix_basis = parent.matrix_world.inverted() @ world
    ob[BASELINE] = encode_matrix(ob.matrix_basis)
    if settings.session_kind in {"CREATURE", "JETPACK"}:
        ob[FRAME_BONE] = record["bone"].strip()
    return ob


def clear_session(settings):
    """Remove temporary editing objects and release the session references."""
    collection = settings.session_collection
    # someone may have put their own objects in this collection so
    # only remove handles from this session
    for ob in session_handles(settings):
        bpy.data.objects.remove(ob, do_unlink=True)
    if settings.session_kind == "JETPACK" and settings.session_id:
        settings.jet_layout_owner = None
        settings.jet_bones.clear()
        for curve in list(bpy.data.curves):
            if not curve.users and curve.get(TAG) == settings.session_id:
                bpy.data.curves.remove(curve)
    if collection and not collection.objects and not collection.children:
        bpy.data.collections.remove(collection)
    settings.session_owner = None
    settings.session_collection = None
    settings.session_id = ""
    settings.session_snapshot = ""
    settings.session_mode = ""
    settings.session_preset = ""
    settings.session_rig = None
    settings.session_kind = ""
    settings.session_unit_scale = 1.0


def begin_session(context, owner, mode, preset_key=""):
    """Build temporary handles and keep the original records for the Apply check."""
    settings = context.scene.swt_toolbox
    if settings.session_id:
        raise ValueError("Apply or cancel the current editing session first.")
    if not owner or owner.type != "MESH" or not owner.is_editable:
        raise ValueError("Select an editable mesh.")

    # if we started on the weapon tab with a rigged mesh we still need the creature editor
    linked = skeleton.linked_rig(owner)
    if mode == "PRESET" and (linked or settings.tab == "CREATURE"):
        raise ValueError("Use the Creature editor for a rigged mesh.")
    kind = "CREATURE" if linked or settings.tab == "CREATURE" else "WEAPON"
    rig = (linked or settings.reference_rig) if kind == "CREATURE" else None
    if kind == "CREATURE" and not rig:
        raise ValueError("Select a reference skeleton in the Creature tab.")
    scale = skeleton.baked_scale(rig) if rig else 1.0

    if mode == "PRESET":
        original = presets.get_records(preset_key)
        if original is None:
            raise ValueError("This preset has no coordinates yet.")
    else:
        original = read_records(owner)
    if mode == "EXISTING" and (PROPERTY not in owner or not original):
        raise ValueError("This mesh has no attachment records to edit.")
    for record in original:
        validate_record(record)
        if rig:
            frame_bone, _ = skeleton.attachment_bone(rig, record["bone"])
            skeleton.bone_frame(rig, frame_bone, scale)
    # keep the original data as it was when we opened the editor so
    # we can spot changes made elsewhere
    snapshot = owner.get(PROPERTY, None)
    if snapshot is not None and not isinstance(snapshot, str):
        raise ValueError("Attachment data must be a JSON string.")

    settings.tab = kind
    settings.session_kind = kind
    settings.session_owner = owner
    settings.session_rig = rig
    settings.session_unit_scale = scale
    settings.session_id = uuid.uuid4().hex
    settings.session_snapshot = json.dumps(snapshot)
    settings.session_mode = mode
    settings.session_preset = preset_key
    collection = bpy.data.collections.new("SWTOR Attachment Handles")
    context.scene.collection.children.link(collection)
    settings.session_collection = collection
    # the handles are our working copy, cancelling just removes them and leaves the mesh alone
    try:
        for index, record in enumerate(original):
            make_handle(settings, record, index)
        context.view_layer.update()
        handles = session_handles(settings)
        select_only(context, handles[0] if handles else owner)
    except Exception:
        clear_session(settings)
        raise


def collect_records(context):
    """Validate the preview and convert each handle back into a GR2 record."""
    settings = context.scene.swt_toolbox
    owner = settings.session_owner
    if not owner or owner.type != "MESH":
        raise ValueError("The source mesh is no longer available.")
    parent = session_parent(settings)
    if not parent:
        raise ValueError("The reference skeleton is no longer available.")
    context.view_layer.update()
    result = []
    for ob in session_handles(settings):
        if ob.parent != parent:
            raise ValueError("A handle was reparented. Restore its parent or cancel.")
        record = json.loads(ob[RECORD])
        validate_record(record)
        bone = ob.swt_handle_bone.strip()
        if settings.session_kind in {"CREATURE", "JETPACK"}:
            if ob.get(FRAME_BONE, record["bone"].strip()) != bone:
                raise ValueError(
                    "The bone change could not be previewed. Choose a usable bone or reopen the editor."
                )
        if settings.session_kind == "CREATURE":
            _, missing = skeleton.attachment_bone(settings.session_rig, bone)
            if not missing:
                bone = skeleton.file_bone_name(settings.session_rig, bone)
        # put the handle back into the same local space the game reads it from
        local = record_frame(settings, bone).inverted() @ ob.matrix_world
        original = decode_matrix(record["matrix"])
        unchanged = bone == record["bone"] and matrix_close(
            ob.matrix_basis, decode_matrix(list(ob[BASELINE]))
        )
        # keep the original numbers for untouched points so we don't
        # introduce rounding errors each time we edit
        if not unchanged and not matrix_close(local, original):
            if not matrix_close(local, Matrix.LocRotScale(*local.decompose())):
                raise ValueError("A handle contains shear, which cannot be stored safely.")
            record["matrix"] = encode_matrix(local)
        record["name"] = ob.swt_handle_name.strip()
        record["bone"] = bone
        if not record["name"]:
            raise ValueError("Attachment names cannot be empty.")
        validate_record(record)
        result.append(record)
    return result


def editor_owner(context):
    # weapons can still use the active mesh unless it actually needs the creature editor
    active = context.active_object
    if context.scene.swt_toolbox.tab == "CREATURE" or skeleton.linked_rig(active):
        return selection.single(context)
    return active if active and active.select_get() else None


def editor_hint(context, preset=False):
    # use the same checks for the button and its tooltip so we explain why it's greyed out
    settings = context.scene.swt_toolbox
    if preset and not presets.library().get(settings.weapon_preset):
        return "Coordinates are not available yet for this preset."
    owner = editor_owner(context)
    if context.mode != "OBJECT" or not owner or owner.type != "MESH" or not owner.is_editable:
        return "Select one editable mesh in Object Mode."
    linked = skeleton.linked_rig(owner)
    if preset and linked:
        return "Select an unrigged weapon mesh to preview a preset."
    if settings.tab == "CREATURE" and not (linked or settings.reference_rig):
        return "Choose a target skeleton for this mesh."
    return ""


class SWT_OT_begin_attachments(bpy.types.Operator):
    bl_idname = "swt.begin_attachments"
    bl_label = "Open Attachment Editor"
    bl_options = {"REGISTER", "UNDO"}

    mode: bpy.props.EnumProperty(
        items=(
            ("EXISTING", "Edit existing", ""),
            ("CUSTOM", "Custom attachments", ""),
            ("PRESET", "Preset", ""),
        ),
        default="EXISTING",
    )

    @classmethod
    def description(cls, context, properties):
        preset = properties.mode == "PRESET"
        hint = editor_hint(context, preset)
        if hint:
            return hint
        if preset:
            return "Preview the preset before applying it to the weapon."
        return "Reposition existing attachments or add new attachment data."

    @classmethod
    def poll(cls, context):
        obj = editor_owner(context)
        return bool(
            context.mode == "OBJECT"
            and obj
            and obj.type == "MESH"
            and obj.is_editable
            and not context.scene.swt_toolbox.session_id
        )

    def invoke(self, context, event):
        obj = editor_owner(context)
        if self.mode == "PRESET" and PROPERTY in obj:
            return context.window_manager.invoke_props_dialog(self, width=380)
        return self.execute(context)

    def draw(self, context):
        self.layout.label(
            text="Applying this preset will replace existing attachments.", icon="ERROR"
        )
        self.layout.label(text="Cancel the editor to keep the original data.")

    def execute(self, context):
        settings = context.scene.swt_toolbox
        try:
            begin_session(context, editor_owner(context), self.mode, settings.weapon_preset)
        except (ValueError, TypeError, RuntimeError, KeyError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class SWT_OT_add_attachment(bpy.types.Operator):
    bl_idname = "swt.add_attachment"
    bl_label = "Add"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(
            context.scene.swt_toolbox.session_owner
            and context.scene.swt_toolbox.session_id
            and context.scene.swt_toolbox.session_kind != "JETPACK"
        )

    def execute(self, context):
        settings = context.scene.swt_toolbox
        handles = session_handles(settings)
        names = {ob.swt_handle_name for ob in handles}
        number = 1
        while f"attachment_{number:02}" in names:
            number += 1
        try:
            bone = ""
            if settings.session_kind == "CREATURE":
                active = context.active_object
                bone = (
                    active.swt_handle_bone
                    if is_handle(settings, active)
                    else skeleton.default_bone(settings.session_rig)
                )
            record = {
                "name": f"attachment_{number:02}",
                "bone": bone,
                "matrix": encode_matrix(Matrix.Identity(4)),
            }
            # the cursor is in world space even when we're adding a point to a bone
            local = Matrix.Translation(
                record_frame(settings, bone).inverted() @ context.scene.cursor.location
            )
            index = max((ob.get(ORDER, 0) for ob in handles), default=-1) + 1
            ob = make_handle(settings, record, index, local)
            context.view_layer.update()
            select_only(context, ob)
        except (ValueError, RuntimeError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class SWT_OT_remove_attachment(bpy.types.Operator):
    bl_idname = "swt.remove_attachment"
    bl_label = "Remove"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.scene.swt_toolbox.session_kind != "JETPACK" and is_handle(
            context.scene.swt_toolbox, context.active_object
        )

    def execute(self, context):
        owner = context.scene.swt_toolbox.session_owner
        bpy.data.objects.remove(context.active_object, do_unlink=True)
        select_only(context, owner)
        return {"FINISHED"}


class SWT_OT_apply_attachments(bpy.types.Operator):
    bl_idname = "swt.apply_attachments"
    bl_label = "Apply Attachments"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.scene.swt_toolbox.session_id)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        settings = context.scene.swt_toolbox
        self.layout.label(text="Write attachment records to the source mesh?")
        if settings.session_kind == "JETPACK":
            if settings.session_mode == "SINGLE":
                self.layout.label(text="Both primary points will share one bone and transform.")
            if settings.jet_overwrite:
                self.layout.label(
                    text="Replaces all attachments, including other effects.", icon="ERROR"
                )
            else:
                self.layout.label(
                    text="Updates matching thrusters and keeps other points.", icon="INFO"
                )
        elif settings.session_owner and PROPERTY in settings.session_owner:
            self.layout.label(text="Existing attachment records will be replaced.", icon="ERROR")

    def execute(self, context):
        settings = context.scene.swt_toolbox
        owner = settings.session_owner
        try:
            if not owner or not owner.is_editable:
                raise ValueError("The source mesh is unavailable or not editable.")
            # don't overwrite edits made in the custom properties while the handles were out
            if json.dumps(owner.get(PROPERTY, None)) != settings.session_snapshot:
                raise ValueError(
                    "Source data changed during editing. Cancel and reopen the editor."
                )
            records = collect_records(context)
            if settings.session_kind == "JETPACK":
                from .jetpack import merge

                records = merge(settings, records)
            raw = json.dumps(records, allow_nan=False)
            owner[PROPERTY] = raw
            clear_session(settings)
            select_only(context, owner)
        except (ValueError, TypeError, RuntimeError, KeyError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Applied {len(records)} attachment records.")
        return {"FINISHED"}


class SWT_OT_cancel_attachments(bpy.types.Operator):
    bl_idname = "swt.cancel_attachments"
    bl_label = "Cancel Editing"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.scene.swt_toolbox.session_id)

    def execute(self, context):
        settings = context.scene.swt_toolbox
        owner = settings.session_owner
        clear_session(settings)
        select_only(context, owner)
        return {"FINISHED"}


def draw_editor(layout, context, settings):
    layout.label(text=f"{len(session_handles(settings))} attachment handles")
    if settings.session_mode == "PRESET":
        layout.label(
            text="Preset preview: "
            + presets.LABELS.get(settings.session_preset, settings.session_preset),
            icon="INFO",
        )
    layout.label(text="New points start at the 3D cursor.", icon="INFO")
    active = context.active_object
    if is_handle(settings, active):
        box = layout.box()
        box.prop(active, "swt_handle_name")
        if settings.session_kind == "CREATURE" and settings.session_rig:
            box.prop_search(active, "swt_handle_bone", settings.session_rig.data, "bones")
            try:
                root, missing = skeleton.attachment_bone(
                    settings.session_rig, active.swt_handle_bone.strip()
                )
                if missing:
                    box.label(text="Bone missing · previewing from " + root, icon="ERROR")
                    box.label(text="Original bone name is kept on Apply.", icon="INFO")
            except ValueError as exc:
                box.label(text=str(exc), icon="ERROR")
            box.label(text="Changing the bone moves the handle with it.", icon="INFO")
        else:
            box.prop(active, "swt_handle_bone")
    else:
        layout.label(text="Select a handle to edit its fields.", icon="INFO")
    row = layout.row(align=True)
    row.operator("swt.add_attachment", icon="ADD")
    row.operator("swt.remove_attachment", icon="REMOVE")
    apply_row = layout.row()
    apply_row.operator_context = "INVOKE_DEFAULT"
    apply_row.operator("swt.apply_attachments", icon="CHECKMARK")
    layout.operator("swt.cancel_attachments", icon="X")


def draw_weapon(layout, context, settings):
    if settings.session_id:
        draw_editor(layout, context, settings)
        return
    owner = editor_owner(context)
    box = layout.box()
    box.enabled = not skeleton.linked_rig(owner)
    box.label(text="Attachment Preset")
    box.prop(settings, "weapon_preset", text="")
    row = box.row()
    row.enabled = not editor_hint(context, preset=True)
    row.operator_context = "INVOKE_DEFAULT"
    row.operator("swt.begin_attachments", text="Preview Preset", icon="PRESET").mode = "PRESET"
    if row.enabled and PROPERTY in owner:
        box.label(text="Applying replaces existing records.", icon="ERROR")

    draw_modify(layout, context)


def draw_modify(layout, context):
    editor = layout.box()
    editor.label(text="Attachment Editor")
    row = editor.row()
    row.enabled = not editor_hint(context)
    row.operator(
        "swt.begin_attachments", text="Modify Attachments", icon="EMPTY_AXIS"
    ).mode = "CUSTOM"


def draw_creature(layout, context, settings):
    if settings.session_id:
        draw_editor(layout, context, settings)
        return

    # leaving the creature presets here until we decide what we want to do with them
    # presets_box = layout.box()
    # presets_box.label(text='Creature Presets')

    draw_modify(layout, context)


CLASSES = (
    SWT_OT_begin_attachments,
    SWT_OT_add_attachment,
    SWT_OT_remove_attachment,
    SWT_OT_apply_attachments,
    SWT_OT_cancel_attachments,
)


def register_properties():
    bpy.types.Object.swt_handle_name = bpy.props.StringProperty(
        name="Attachment name", update=update_name
    )
    bpy.types.Object.swt_handle_bone = bpy.props.StringProperty(
        name="Parent bone", update=update_bone
    )


def unregister_properties():
    # clean up any handles we've left out before removing the properties they use
    for scene in bpy.data.scenes:
        if hasattr(scene, "swt_toolbox") and scene.swt_toolbox.session_id:
            clear_session(scene.swt_toolbox)
    del bpy.types.Object.swt_handle_bone
    del bpy.types.Object.swt_handle_name
