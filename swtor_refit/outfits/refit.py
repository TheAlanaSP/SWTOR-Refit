"""Choose the target bodies, fit copies and roll back if a batch fails."""

import re

import bpy

from .deform import OutfitFit, fitted_coords

TYPES = [
    (tag, tag + "  " + label, label)
    for tag, label in (
        ("BMN", "Male Normal"),
        ("BMA", "Male Athletic"),
        ("BMS", "Male Strong"),
        ("BMF", "Male Fat"),
        ("BFN", "Female Normal"),
        ("BFA", "Female Athletic"),
        ("BFS", "Female Strong"),
        ("BFB", "Female Busty"),
    )
]


# keep the original eight indices for saved files and only add all to the target dropdown
ALL_TARGETS = TYPES + [("ALL", "All Body Types", "Fit the selection to every other body type")]


def target_items(settings, context):
    return ALL_TARGETS if settings.allow_all_bodies else TYPES


def reset_batch_target(settings, context):
    # once all is hidden blender can no longer resolve its name so check the saved index
    if not settings.allow_all_bodies and settings.get("fit_target") == len(TYPES):
        settings.fit_target = "BMS"


def renamed(name, source, target):
    # only swap the body tag when it's a separate part of the name
    pattern = r"(?<![a-zA-Z0-9])" + source + r"(?![a-zA-Z0-9])"
    return re.sub(
        pattern, lambda m: target.lower() if m[0].islower() else target, name, flags=re.IGNORECASE
    )


def fit_one_body(context, settings, objects, src, dst, rig, collections, copies, meshes):
    from ..attachments.jetpack import retarget

    thrusters = 0
    fit = OutfitFit(src, dst)
    # legacy uses the 0.8.8 fit on each piece individually, the
    # newer fit can see the rest of the selection
    if settings.fit_legacy:
        results = [fitted_coords(o, fit, settings.fit_scale) for o in objects]
    else:
        from .scaling import fit_selection

        results = fit_selection(objects, fit, settings.fit_scale, settings.fit_ease / 100)
    collection = bpy.data.collections.new(f"Outfits {src} to {dst}")
    collections.append(collection)
    context.scene.collection.children.link(collection)
    for obj, coords in zip(objects, results):
        # copy the mesh data as well as the object or we'd be changing
        # the original outfit too
        duplicate = obj.copy()
        copies.append(duplicate)
        mesh = obj.data.copy()
        meshes.append(mesh)
        duplicate.data = mesh
        thrusters += retarget(obj, duplicate, coords, src, dst, settings.fit_scale)
        duplicate.name = renamed(obj.name, src, dst) + " Fit " + dst
        mesh.vertices.foreach_set("co", coords)
        mesh.update()
        collection.objects.link(duplicate)
        # keep the copy where it is whether we're giving it a new
        # skeleton or leaving it unbound
        duplicate.parent = rig
        duplicate.matrix_parent_inverse.identity()
        duplicate.matrix_world = obj.matrix_world.copy()
        armatures = [m for m in duplicate.modifiers if m.type == "ARMATURE"]
        if rig and not armatures and duplicate.vertex_groups:
            armatures.append(duplicate.modifiers.new("Armature", "ARMATURE"))
        for modifier in armatures:
            modifier.object = rig
        if "gr2_original_name" in duplicate:
            duplicate["gr2_original_name"] = renamed(duplicate["gr2_original_name"], src, dst)
        # clear the old grouping so io tools doesn't bundle the refit
        # back in with the original on export
        for key in ("gr2_source_id", "gr2_source_name", "gr2_mesh_index", "gr2_mesh_count"):
            if key in duplicate:
                del duplicate[key]
    return thrusters


class SWT_OT_fit_outfits(bpy.types.Operator):
    bl_idname = "swt.fit_outfits"
    bl_label = "Fit Selected Copies"
    bl_description = "Fit selected meshes in their rest position and keep the originals"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and not context.scene.swt_toolbox.session_id

    def invoke(self, context, event):
        if context.scene.swt_toolbox.fit_target == "ALL":
            return context.window_manager.invoke_props_dialog(self, width=380)
        return self.execute(context)

    def draw(self, context):
        count = sum(o.type == "MESH" for o in context.selected_objects)
        total = len(TYPES) - 1
        self.layout.label(text=f"Create {count * total} copies across {total} body types?")
        self.layout.label(text="Each set starts hidden in its own collection.")
        self.layout.label(text="Weights are kept. No target skeleton is assigned.")
        self.layout.label(text="Large outfits may take a while.", icon="INFO")

    def execute(self, context):
        settings = context.scene.swt_toolbox
        src, dst = settings.body_type, settings.fit_target
        batch = dst == "ALL"
        # a single target rig won't fit seven different bodies
        rig = None if batch else settings.reference_rig
        objects = [o for o in context.selected_objects if o.type == "MESH"]
        # check the whole selection first so we don't quietly leave a piece out of the outfit
        empty = [o.name for o in objects if not o.data or not o.data.vertices]
        if empty:
            names = ", ".join(empty[:3])
            if len(empty) > 3:
                names += f" and {len(empty) - 3} more"
            self.report(
                {"ERROR"},
                f"Cannot refit {names}. Each mesh needs vertex data. "
                "Add vertices or deselect the empty meshes.",
            )
            return {"CANCELLED"}
        if (
            not objects
            or src == "AUTO"
            or src == dst
            or dst not in {t[0] for t in target_items(settings, context)}
        ):
            self.report({"ERROR"}, "Select outfit meshes and two different body types.")
            return {"CANCELLED"}
        if rig and rig not in list(context.scene.objects):
            self.report({"ERROR"}, "Choose a target armature in this scene.")
            return {"CANCELLED"}
        targets = [tag for tag, _, _ in TYPES if tag != src] if batch else [dst]
        collections, copies, meshes = [], [], []
        thrusters = 0
        wm = context.window_manager
        if batch:
            wm.progress_begin(0, len(targets))
        try:
            # always go back to the originals so we don't carry changes from one fit into the next
            for index, target in enumerate(targets, 1):
                thrusters += fit_one_body(
                    context, settings, objects, src, target, rig, collections, copies, meshes
                )
                if batch:
                    wm.progress_update(index)
            context.view_layer.update()
            if batch:
                # leave the originals selected and use the outliner eye to show one fit at a time
                layers = context.view_layer.layer_collection.children
                for collection in collections:
                    layers[collection.name].hide_viewport = True
        except Exception as exc:
            # if a later body fails remove the earlier copies from this run as well
            for obj in copies:
                bpy.data.objects.remove(obj, do_unlink=True)
            for mesh in meshes:
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
            for collection in collections:
                bpy.data.collections.remove(collection)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        finally:
            if batch:
                wm.progress_end()
        if batch:
            summary = f"Created {len(copies)} copies in {len(collections)} hidden collections."
        else:
            for obj in list(context.selected_objects):
                obj.select_set(False)
            for obj in copies:
                obj.select_set(True)
            context.view_layer.objects.active = copies[0]
            settings.body_type = dst
            summary = f"Fitted {len(copies)} meshes to {dst}."
        extra = f" Retargeted {thrusters} thrusters." if thrusters else ""
        self.report({"INFO"}, f"{summary}{extra} Check seams and bone bounds.")
        # we can still fit an unweighted piece but it may need rigging afterwards
        # the groups can still be there even if nobody's assigned any weights to them
        unweighted = [
            o.name
            for o in objects
            if not o.vertex_groups
            or not any(g.weight > 0 for v in o.data.vertices for g in v.groups)
        ]
        if unweighted:
            more = f" and {len(unweighted) - 1} more" if len(unweighted) > 1 else ""
            self.report(
                {"WARNING"}, f"Refit complete. No vertex weights found on {unweighted[0]}{more}."
            )
        return {"FINISHED"}


def draw(box, context, settings, source_rig):
    box.prop(settings, "fit_target", text="Target")
    # if the selection panel is showing the source skeleton we need the target picker down here
    if source_rig and settings.fit_target != "ALL":
        picker = box.column(align=True)
        picker.label(text="Target Skeleton")
        picker.prop(settings, "reference_rig", text="")
    box.prop(settings, "fit_legacy")
    box.prop(settings, "fit_scale", text="Reference scale")
    if not settings.fit_legacy:
        box.prop(settings, "fit_ease", slider=True)
    row = box.row()
    row.enabled = settings.body_type != settings.fit_target
    row.operator_context = "INVOKE_DEFAULT"
    row.operator(
        "swt.fit_outfits",
        text="Fit All Body Types" if settings.fit_target == "ALL" else "Fit Selected Copies",
        icon="DUPLICATE",
    )
