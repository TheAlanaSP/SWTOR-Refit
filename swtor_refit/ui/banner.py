"""Draw the wide logo in the 3d view sidebar."""

import bpy

from . import icons

_handler = None
_pending = {}
_texture = None
_failed = False


def reserve(row, context):
    if _handler is None or _failed or context is None:
        return False
    region = context.region
    if region.type != "UI" or region.active_panel_category != "SWTOR":
        return False
    logo = icons.get_icons().get("plugin_icon")
    if not logo:
        return False
    width, height = logo.image_size
    if not width or not height:
        return False

    # keep the logo at its original proportions and leave a bit of room for the tabs
    scale = context.preferences.system.ui_scale
    w = min(108 * scale, region.width - 60 * scale)
    if w <= 0:
        return False
    h = w * height / width
    row.scale_y = (h + 8 * scale) / (20 * scale)
    row.label(text="")
    # only draw in the sidebar that asked for it on this redraw
    _pending[region.as_pointer()] = (w, h, scale)
    return True


def draw():
    global _texture, _failed
    region = bpy.context.region
    size = _pending.pop(region.as_pointer(), None)
    if not size or region.active_panel_category != "SWTOR":
        return
    try:
        import gpu
        from gpu_extras.presets import draw_texture_2d

        w, h, scale = size
        # use the top of the scrolling content so the logo goes up with the panel
        _, top = region.view2d.view_to_region(0, 0, clip=False)
        x = round((region.width - 20 * scale - w) / 2)
        y = round(top - 35 * scale - h)
        if y >= region.height or y + h <= 0:
            return
        if _texture is None:
            # reuse the preview pixels so we don't add an image to the user's blend file
            logo = icons.get_icons()["plugin_icon"]
            data = gpu.types.Buffer(
                "FLOAT", len(logo.image_pixels_float), logo.image_pixels_float[:]
            )
            _texture = gpu.types.GPUTexture(tuple(logo.image_size), format="RGBA8", data=data)
        previous = gpu.state.blend_get()
        try:
            gpu.state.blend_set("ALPHA_PREMULT")
            draw_texture_2d(_texture, (x, y), round(w), round(h))
        finally:
            gpu.state.blend_set(previous)
    except Exception as error:
        print(f"Refit is using the standard logo preview: {error}")
        _failed = True
        region.tag_redraw()


def register():
    global _handler
    if not bpy.app.background and _handler is None:
        _handler = bpy.types.SpaceView3D.draw_handler_add(draw, (), "UI", "POST_PIXEL")


def unregister():
    global _handler, _texture, _failed
    if _handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handler, "UI")
        _handler = None
    _pending.clear()
    _texture = None
    _failed = False
