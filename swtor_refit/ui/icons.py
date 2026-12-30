"""Shared Blender previews for the sidebar icons."""

import bpy.utils.previews

from ..core.paths import IMAGES

preview_collections = {}

ICON_FILES = {
    "plugin_icon": "plugin_icon.png",
    "discord": "discord.png",
    "thrusters": "thrusters.png",
    "guides": "guides.png",
}


def get_icons():
    """Return the shared preview collection, or an empty mapping before registration."""
    return preview_collections.get("ui_icons", {})


def icon_kwargs(name, fallback):
    """Use a custom preview when available, otherwise a Blender icon."""
    preview = get_icons().get(name)
    return {"icon_value": preview.icon_id} if preview else {"icon": fallback}


# load the images once when we enable the addon so we're not
# reading them every time the panel redraws
def register_icons():
    if "ui_icons" in preview_collections:
        return
    collection = bpy.utils.previews.new()
    try:
        for name, filename in ICON_FILES.items():
            path = IMAGES / filename
            if path.is_file():
                try:
                    collection.load(name, str(path), "IMAGE")
                except (OSError, RuntimeError) as exc:
                    print(f"SWTOR Refit could not load {filename}: {exc}")
        preview_collections["ui_icons"] = collection
    except Exception:
        bpy.utils.previews.remove(collection)
        raise


# blender still holds onto the previews if we just clear the dictionary
def unregister_icons():
    for collection in preview_collections.values():
        bpy.utils.previews.remove(collection)
    preview_collections.clear()
