"""Transfer selected GR2 metadata from a source mesh to selected target meshes."""

import bpy

FLAGS = ("gr2_lod", "gr2_bit_flag1", "gr2_bit_flag2", "gr2_type_flag")
MATERIALS = ("gr2_material_names", "gr2_has_material_table", "gr2_piece_metadata")
GROUPING = ("gr2_source_id", "gr2_source_name", "gr2_mesh_index", "gr2_mesh_count")
KNOWN = set(FLAGS + MATERIALS + GROUPING + ("gr2_attachment_bones", "gr2_original_name"))
OPTIONS = (
    ("flags", FLAGS),
    ("attachments", ("gr2_attachment_bones",)),
    ("materials", MATERIALS),
    ("original_name", ("gr2_original_name",)),
    ("grouping", GROUPING),
)


def mesh_poll(_self, obj):
    return obj.type == "MESH"


# we can leave the source selected along with the meshes we're copying the data to
def targets_for(context, source):
    return [obj for obj in context.selected_objects if obj.type == "MESH" and obj != source]


def selected_keys(source, settings):
    keys = [
        key
        for option, group in OPTIONS
        if getattr(settings, option)
        for key in group
        if key in source
    ]
    # other should never pick up something we've deliberately unticked above
    if settings.other:
        keys.extend(key for key in source.keys() if key.startswith("gr2_") and key not in KNOWN)
    return keys


def copy_value(value):
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if hasattr(value, "to_list"):
        return value.to_list()
    return value


# io tools stores the bounds as a collection so we need to match them up by bone name
def transfer_bounds(source, target, overwrite):
    source_bounds = getattr(source, "bone_bounds", None)
    target_bounds = getattr(target, "bone_bounds", None)
    if source_bounds is None or target_bounds is None:
        return 0, 0
    written = kept = 0
    for item in source_bounds:
        entry = target_bounds.get(item.name)
        if entry is not None and not overwrite:
            kept += 1
            continue
        if entry is None:
            entry = target_bounds.add()
            entry.name = item.name
        entry.bounds = tuple(item.bounds)
        written += 1
    return written, kept


class SWT_OT_use_active(bpy.types.Operator):
    bl_idname = "swt.use_active_source"
    bl_label = "Use Active Mesh"
    bl_description = "Set the active mesh as the GR2 data source"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.active_object and context.active_object.type == "MESH")

    def execute(self, context):
        context.scene.swt_toolbox.source = context.active_object
        return {"FINISHED"}


class SWT_OT_transfer(bpy.types.Operator):
    bl_idname = "swt.transfer_gr2_data"
    bl_label = "Transfer to Selected Meshes"
    bl_description = "Copy the chosen GR2 metadata to selected meshes other than the source"
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=390)

    def draw(self, context):
        layout = self.layout
        settings = context.scene.swt_toolbox
        source = settings.source
        targets = targets_for(context, source)
        layout.label(text="Source: " + (source.name if source else "Not selected"))
        layout.label(text=f"Target meshes: {len(targets)}")
        layout.label(text="Overwrite existing data" if settings.overwrite else "Keep existing data")
        if settings.grouping:
            layout.label(text="Source grouping can combine meshes on export.", icon="ERROR")
        layout.label(text="Only the checked metadata will be copied.")

    def execute(self, context):
        settings = context.scene.swt_toolbox
        source = settings.source
        if context.mode != "OBJECT":
            self.report({"ERROR"}, "Switch to Object Mode before transferring.")
            return {"CANCELLED"}
        if not source or source.type != "MESH":
            self.report({"ERROR"}, "Choose a source mesh.")
            return {"CANCELLED"}
        targets = targets_for(context, source)
        if not targets:
            self.report({"ERROR"}, "Select at least one target mesh besides the source.")
            return {"CANCELLED"}
        keys = selected_keys(source, settings)
        bounds = getattr(source, "bone_bounds", None) if settings.bounds else None
        if not keys and not (bounds and len(bounds)):
            self.report({"WARNING"}, "The source has no data in the selected categories.")
            return {"CANCELLED"}
        values = {key: copy_value(source[key]) for key in keys}
        changed = kept = 0
        # check each mesh separately as some may already have part of the data we're transferring
        for target in targets:
            if not target.is_editable:
                self.report({"WARNING"}, f"{target.name}: target is not editable.")
                continue
            written = 0
            try:
                for key, value in values.items():
                    if key in target and not settings.overwrite:
                        kept += 1
                        continue
                    target[key] = value
                    written += 1
                if settings.bounds:
                    count, skipped = transfer_bounds(source, target, settings.overwrite)
                    written += count
                    kept += skipped
            except (TypeError, ValueError, RuntimeError) as exc:
                self.report({"WARNING"}, f"{target.name}: {exc}")
            if written:
                changed += 1
        self.report({"INFO"}, f"Updated {changed} mesh(es). Kept {kept} existing entries.")
        return {"FINISHED"} if changed else {"CANCELLED"}


CLASSES = (SWT_OT_use_active, SWT_OT_transfer)
