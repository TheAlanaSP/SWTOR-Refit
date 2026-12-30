"""Sidebar layout for SWTOR Refit."""

import bpy

from ..attachments import editor, jetpack
from ..core import selection
from ..outfits import refit
from . import banner, icons

TABS = (("DATA", "Data"), ("WEAPON", "Weapon"), ("CREATURE", "Creature"), ("OUTFITS", "Outfits"))
DISCORD_URL = "https://discord.gg/NZadazQAcH"
GUIDES_URL = "https://github.com/SWTOR-Slicers/WikiPedia/wiki"


def section_header(box, title):
    """Draw a fixed heading inside its section box."""
    row = box.row()
    row.alignment = "CENTER"
    row.label(text=title)


def draw_header(layout, settings, context=None):
    previews = icons.get_icons()
    row = layout.row(align=True)
    row.alignment = "CENTER"
    if not banner.reserve(row, context):
        if "plugin_icon" in previews:
            row.template_icon(icon_value=previews["plugin_icon"].icon_id, scale=5.5)
        else:
            row.label(text="", icon="PLUGIN")

    links = layout.box().row(align=True)
    links.operator(
        "swt.open_link", text="Discord", **icons.icon_kwargs("discord", "COMMUNITY")
    ).link = "DISCORD"
    links.operator(
        "swt.open_link", text="Wiki", **icons.icon_kwargs("guides", "HELP")
    ).link = "GUIDES"
    links.prop(settings, "show_settings", text="", icon="PREFERENCES", toggle=True)
    # the cog just shows the settings here, the actual display options are shared across files
    if settings.show_settings:
        prefs = editor.display_preferences()
        if prefs:
            box = layout.box()
            section_header(box, "Attachment Handles")
            box.prop(prefs, "handle_shape")
            box.prop(prefs, "handle_size", slider=True)
            row = box.row()
            row.prop(prefs, "handle_names")
            row.prop(prefs, "handle_front")

        box = layout.box()
        section_header(box, "Jetpack Guides")
        row = box.row()
        row.enabled = not settings.session_id
        row.prop(settings, "jet_raw")
        box = layout.box()
        section_header(box, "Outfit Refit (BETA)")
        box.prop(settings, "allow_all_bodies")


def draw_selection(layout, context, settings):
    box = layout.box()
    section_header(box, "Selection")
    # selecting the guides changes blender's selection but we're still editing the same mesh
    items = selection.meshes(context)
    if settings.session_id:
        items = [settings.session_owner] if settings.session_owner else []
    title = items[0].name if len(items) == 1 else f"{len(items)} meshes selected"
    box.label(text=title, icon="MESH_DATA")
    rigs = selection.current_rigs(items)
    rig = settings.session_rig or (next(iter(rigs)) if len(rigs) == 1 else None)
    if rig:
        row = box.row(align=True)
        row.label(text=rig.name, icon="ARMATURE_DATA")
        row.label(text="", icon="CHECKMARK")
    elif len(rigs) > 1:
        box.label(text="Mixed skeletons", icon="ARMATURE_DATA")
    # a detected rig belongs to the source, the copies may need a different one
    if not rig:
        picker = box.column(align=True)
        picker.enabled = not settings.session_id and not (
            settings.tab == "OUTFITS" and settings.fit_target == "ALL"
        )
        picker.label(text="Target Skeleton")
        picker.prop(settings, "reference_rig", text="")
    return items, rig


def draw_transfer(layout, settings):
    source = layout.box()
    source.label(text="Source Mesh")
    source.prop(settings, "source", text="")
    source.operator("swt.use_active_source", icon="EYEDROPPER")

    options = layout.box()
    options.label(text="Data to Transfer")
    for option in (
        "flags",
        "attachments",
        "materials",
        "bounds",
        "original_name",
        "other",
        "grouping",
    ):
        options.prop(settings, option)
    if settings.grouping:
        options.label(text="Grouping may combine meshes on export.", icon="ERROR")
    if settings.bounds and not hasattr(bpy.types.Object, "bone_bounds"):
        options.label(text="Bone bounds require SWTOR IO Tools.", icon="INFO")

    action = layout.box()
    action.prop(settings, "overwrite")
    row = action.row()
    # go through the confirmation first so we can see how many meshes we're about to change
    row.operator_context = "INVOKE_DEFAULT"
    row.operator("swt.transfer_gr2_data", icon="DUPLICATE")


# wrapping the links lets us give each button its own tooltip
class SWT_OT_open_link(bpy.types.Operator):
    bl_idname = "swt.open_link"
    bl_label = "Open Community Link"
    link: bpy.props.EnumProperty(items=(("DISCORD", "Discord", ""), ("GUIDES", "Wiki", "")))

    @classmethod
    def description(cls, context, properties):
        return "SWTOR Slicers" if properties.link == "DISCORD" else "SWTOR Slicers Wiki"

    def execute(self, context):
        return bpy.ops.wm.url_open(url=DISCORD_URL if self.link == "DISCORD" else GUIDES_URL)


class SWT_OT_tab(bpy.types.Operator):
    bl_idname = "swt.toolbox_tab"
    bl_label = "Select Refit Tab"
    bl_description = "Switch between Data, Weapon, Creature and Outfit tools"
    tab: bpy.props.EnumProperty(items=[(key, label, "") for key, label in TABS])

    def execute(self, context):
        if context.scene.swt_toolbox.session_id:
            return {"CANCELLED"}
        context.scene.swt_toolbox.tab = self.tab
        return {"FINISHED"}


class SWT_PT_toolbox(bpy.types.Panel):
    bl_label = "Refit"
    bl_idname = "SWT_PT_toolbox"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SWTOR"
    bl_order = -1000

    def draw(self, context):
        layout = self.layout
        settings = context.scene.swt_toolbox
        draw_header(layout, settings, context)

        items, rig = draw_selection(layout, context, settings)
        tabs = layout.box()
        row = tabs.row(align=True)
        # keep apply and cancel in reach while we're editing attachment points
        row.enabled = not bool(settings.session_id)
        for key, label in TABS:
            row.operator("swt.toolbox_tab", text=label, depress=settings.tab == key).tab = key

        if settings.tab == "OUTFITS" or settings.session_kind == "JETPACK":
            editing = settings.session_kind == "JETPACK"
            row = layout.row()
            row.enabled = bool(items) and not editing
            row.prop(settings, "body_type", text="")
            # both tools use the same body type but only the refitter can work on several meshes
            ready = bool(items) and settings.body_type != "AUTO"
            section = layout.box()
            section_header(section, "Position Thrusters" if editing else "Jetpack Attachments")
            section.enabled = editing or ready
            jetpack.draw(section, context, settings)
            if not editing:
                section = layout.box()
                section.enabled = ready
                section_header(section, "Outfit Refit (BETA)")
                refit.draw(section, context, settings, rig)
            return

        section = layout.box()
        if settings.tab == "DATA":
            section_header(section, "GR2 Data Transfer")
            draw_transfer(section, settings)
        elif settings.tab == "WEAPON":
            section_header(section, "Weapon Attachments")
            editor.draw_weapon(section, context, settings)
        else:
            section_header(section, "Creature Attachments")
            editor.draw_creature(section, context, settings)


CLASSES = (SWT_OT_open_link, SWT_OT_tab, SWT_PT_toolbox)
