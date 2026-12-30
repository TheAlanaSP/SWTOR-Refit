# Finding your way around Refit

Start with [the sidebar](../swtor_refit/ui/panels.py). Its draw method checks the selection, shows the active tab and hands off to each tool. To follow a button, search for its operator ID, such as `swt.fit_outfits`, then read the matching execute method.

| If you want to change | Start here |
| --- | --- |
| Registration order and cleanup | [__init__.py](../swtor_refit/__init__.py) |
| Scene settings and defaults | [settings.py](../swtor_refit/settings.py) |
| The wide header and preview icons | [banner.py](../swtor_refit/ui/banner.py) and [icons.py](../swtor_refit/ui/icons.py) |
| Selection and automatic body tags | [selection.py](../swtor_refit/core/selection.py) |
| Data tab and overwrite rules | [transfer.py](../swtor_refit/core/transfer.py) |
| Bone lookup and matrix conversion | [skeleton.py](../swtor_refit/core/skeleton.py) and [transforms.py](../swtor_refit/core/transforms.py) |
| Temporary handles and display preferences | [editor.py](../swtor_refit/attachments/editor.py) |
| Weapon presets and jetpack guides | [presets.py](../swtor_refit/attachments/presets.py) and [jetpack.py](../swtor_refit/attachments/jetpack.py) |

## Following an outfit through the fitter

1. [refit.py](../swtor_refit/outfits/refit.py) checks the source meshes and chooses the target bodies. It tracks new objects and collections so a failed batch can be rolled back.
2. [deform.py](../swtor_refit/outfits/deform.py) reads vertices in reference units and fits each piece using paired landmarks. Look at OutfitFit.deform first, then follow the calls for individual features such as hoods.
3. [scaling.py](../swtor_refit/outfits/scaling.py) handles the selection together, including seams and clearance. Legacy Scaling skips this step. Both paths return vertex coordinates in each object's local space.
4. The operator writes the coordinates to copies. The jetpack retarget function follows the fitted surface and converts each thruster back into its destination bone's local space.

## Files that ship with the extension

[paths.py](../swtor_refit/core/paths.py) points to the three asset folders. Keep images in assets/images, weapon and jetpack data in assets/attachments, and body references in assets/outfits. These files are needed at runtime.

Keep existing Blender operator IDs and saved property names stable when moving code. See [publishing](publishing.md) to rebuild the install ZIP and matching update index.
