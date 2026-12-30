"""SWTOR Refit, a companion to SWTOR IO Tools."""

bl_info = {
    "name": "SWTOR Refit",
    "author": "AlanaSP",
    "version": (1, 0, 0),
    "blender": (4, 5, 0),
    "location": "3D View > Sidebar > SWTOR",
    "description": "Transfer GR2 data, edit attachments and refit SWTOR outfits",
    "category": "3D View",
}

import bpy
from bpy.props import PointerProperty

# blender includes the repository name when it loads an extension.
# preferences need this full name even when the editor lives in a subfolder.
ADDON_ID = __package__

from .attachments import editor, jetpack
from .core import transfer
from .outfits import refit
from .settings import SWT_Settings
from .ui import banner, icons, panels

# order matters here as the settings use the jetpack bone list and the tools use the settings
CLASSES = (
    jetpack.SWT_JetBone,
    SWT_Settings,
    editor.SWT_Preferences,
    *transfer.CLASSES,
    *editor.CLASSES,
    jetpack.SWT_OT_snap_thruster,
    jetpack.SWT_OT_jet_layout,
    jetpack.SWT_OT_jetpack,
    jetpack.SWT_OT_select_thruster,
    refit.SWT_OT_fit_outfits,
    *panels.CLASSES,
)


def register():
    icons.register_icons()
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.swt_toolbox = PointerProperty(type=SWT_Settings)
    editor.register_properties()
    banner.register()


def unregister():
    banner.unregister()
    editor.unregister_properties()
    del bpy.types.Scene.swt_toolbox
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    icons.unregister_icons()
