"""Scene properties shared by the sidebar and operators."""

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    PointerProperty,
    StringProperty,
)

from .attachments import jetpack, presets
from .core import selection, transfer
from .outfits import refit


# we keep these on the scene so each blend file can have its own setup
class SWT_Settings(bpy.types.PropertyGroup):
    show_settings: BoolProperty(name="Show settings", default=False, options={"SKIP_SAVE"})
    tab: EnumProperty(
        name="Tool",
        items=(
            ("DATA", "Data", "GR2 data transfer"),
            ("WEAPON", "Weapon", "Weapon asset tools"),
            ("CREATURE", "Creature", "Creature asset tools"),
            ("OUTFITS", "Outfits", "Fit outfits to different body types"),
        ),
        default="DATA",
    )
    body_selection: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    body_override: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    body_type: EnumProperty(
        name="Body Type",
        items=[("AUTO", "Select Body Type", "Detect from the selected meshes")] + refit.TYPES,
        get=selection.get_body,
        set=selection.set_body,
        options={"SKIP_SAVE"},
    )

    # jetpack preview and apply options
    jet_overwrite: BoolProperty(
        name="Overwrite existing attachments",
        default=True,
        description="Replace the full list with these thrusters. Turn off to keep other points and update matching names",
    )
    jet_bones: bpy.props.CollectionProperty(type=jetpack.SWT_JetBone, options={"HIDDEN"})
    jet_layout: EnumProperty(
        name="Thruster Layout", items=jetpack.LAYOUTS, default="DUAL", options={"SKIP_SAVE"}
    )
    jet_layout_owner: PointerProperty(type=bpy.types.Object, options={"HIDDEN", "SKIP_SAVE"})
    jet_raw: BoolProperty(
        name="Reverse guide direction",
        default=False,
        description="Show the raw orientation of the supplied model. Does not change GR2 data",
    )

    # outfit fitting options
    allow_all_bodies: BoolProperty(
        name="Show All Body Types",
        default=False,
        description="Add a target that fits seven sets of copies. Large outfits may take a while",
        update=refit.reset_batch_target,
    )
    fit_target: EnumProperty(items=refit.target_items, default=2, name="Target body")
    fit_legacy: BoolProperty(
        name="Legacy Scaling",
        default=False,
        description="Use the original 0.8.8 fit for each mesh independently",
    )
    fit_ease: FloatProperty(
        name="Extra clearance",
        default=0,
        min=0,
        max=0.5,
        subtype="PERCENTAGE",
        precision=3,
        description="Additional surface offset as a percentage of body height. Keep at zero for automatic fitting",
    )
    fit_scale: FloatProperty(
        name="Reference scale",
        default=1.0,
        min=0.0001,
        description="Uniform world scale relative to the supplied body scene. Leave at 1 for matching imports",
    )

    # weapon and creature editor defaults
    weapon_preset: EnumProperty(name="Weapon preset", items=presets.PRESET_ITEMS, default="PISTOL")
    reference_rig: PointerProperty(
        name="Target Skeleton",
        type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "ARMATURE",
        description="Reference for unrigged creatures or optional destination for fitted copies",
    )
    # once we select a handle the mesh is no longer active, so we
    # need to remember what we started editing
    session_rig: PointerProperty(type=bpy.types.Object, options={"HIDDEN"})
    session_kind: StringProperty(options={"HIDDEN"})
    session_unit_scale: FloatProperty(default=1.0, options={"HIDDEN"})
    session_owner: PointerProperty(type=bpy.types.Object, options={"HIDDEN"})
    session_collection: PointerProperty(type=bpy.types.Collection, options={"HIDDEN"})
    session_id: StringProperty(options={"HIDDEN"})
    session_snapshot: StringProperty(options={"HIDDEN"})
    session_mode: StringProperty(options={"HIDDEN"})
    session_preset: StringProperty(options={"HIDDEN"})
    # these are the defaults for the data tab, most of the time we
    # only want the attachment records
    source: PointerProperty(name="Source mesh", type=bpy.types.Object, poll=transfer.mesh_poll)
    flags: BoolProperty(name="Flags and LOD", default=False)
    attachments: BoolProperty(name="Attachment records", default=True)
    materials: BoolProperty(name="Material metadata", default=False)
    bounds: BoolProperty(name="Bone bounds", default=False)
    original_name: BoolProperty(name="Original mesh name", default=False)
    other: BoolProperty(name="Other GR2 properties", default=False)
    grouping: BoolProperty(
        name="Source grouping",
        default=False,
        description="Copy file grouping identifiers. This can group targets with the source during export",
    )
    overwrite: BoolProperty(name="Overwrite existing data", default=True)
