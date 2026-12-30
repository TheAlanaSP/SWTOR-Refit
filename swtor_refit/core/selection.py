"""Shared mesh selection and body tag handling for the sidebar."""

import re

import bpy

from .skeleton import linked_rig


def meshes(context):
    return [o for o in getattr(context, "selected_objects", ()) if o.type == "MESH"]


def single(context):
    items = meshes(context)
    return items[0] if len(items) == 1 else None


def current_rigs(items):
    return {linked_rig(o) for o in items}


def key(items):
    # switching active objects within the same selection shouldn't reset our choice
    return ",".join(str(i) for i in sorted(o.session_uid for o in items))


def body_tag(obj):
    # try the name in blender first in case we've already refitted and renamed the mesh
    # only pick up a tag on its own so we don't grab three letters out of a longer word
    for name in (obj.name, str(obj.get("gr2_original_name", ""))):
        tags = set(re.findall(r"(?<![a-z0-9])(bm[nasf]|bf[nasb])(?![a-z0-9])", name.lower()))
        if tags:
            return tags.pop().upper() if len(tags) == 1 else None
    return None


# keep the dropdown tied to the meshes without writing anything to them during redraw
def get_body(settings):
    from ..outfits.refit import TYPES

    if settings.session_kind == "JETPACK":
        # once we're moving a guide the outfit itself usually isn't selected anymore
        tag = settings.session_preset
    else:
        items = meshes(bpy.context)
        if items and settings.body_selection == key(items):
            tag = settings.body_override
        else:
            # if even one piece is untagged or the tags disagree let the user pick the body
            tags = {body_tag(o) for o in items}
            tag = tags.pop() if len(tags) == 1 else None
    return next((i for i, item in enumerate(TYPES, 1) if item[0] == tag), 0)


def set_body(settings, value):
    from ..outfits.refit import TYPES

    # zero takes us back to automatic detection so the actual body types start at one
    settings.body_selection = key(meshes(bpy.context)) if value else ""
    settings.body_override = TYPES[value - 1][0] if value else ""
