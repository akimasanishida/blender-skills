"""Viewport helpers for checking shapes in the live GUI (solid shading), used through the MCP bridge:
    import importlib, view_tools; importlib.reload(view_tools); view_tools.look((x, y, z), (tx, ty, tz), 35)
"""
import bpy
from mathutils import Matrix, Vector


def view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def solid():
    sh = view3d()[1].spaces[0].shading
    sh.type, sh.light, sh.color_type, sh.show_cavity = "SOLID", "STUDIO", "SINGLE", True


def material(hdri="forest.exr", strength=1.0):
    """Material Preview with a neutral HDRI (for the material stage, before the lighting). Look at a part
    in local view: inside an enclosed scene the walls shut the HDRI out. (studio.exr lights from behind: too dark.)"""
    sh = view3d()[1].spaces[0].shading
    sh.type = "MATERIAL"
    sh.use_scene_lights = sh.use_scene_world = False
    sh.studio_light = hdri
    sh.studiolight_intensity = strength
    sh.studiolight_background_alpha = 0.0


def look(eye, tgt, lens=35, ortho=False, shade="SOLID"):
    """Aim the viewport from eye at tgt, level (built from the view direction and world Z, so a view along
    Y does not roll). shade: "SOLID" or "MATERIAL" (Material Preview)."""
    _, area, _ = view3d()
    sp = area.spaces[0]
    r3 = sp.region_3d
    solid() if shade == "SOLID" else material()
    eye, tgt = Vector(eye), Vector(tgt)
    f = (tgt - eye).normalized()
    up = Vector((0, 1, 0)) if abs(f.z) > 0.999 else Vector((0, 0, 1))
    x = f.cross(up).normalized()
    y = x.cross(f)
    r3.view_perspective = "ORTHO" if ortho else "PERSP"
    r3.view_rotation = Matrix((x, y, -f)).transposed().to_quaternion()
    r3.view_location = tgt
    r3.view_distance = (tgt - eye).length
    sp.lens = lens
    redraw()


def local(names):
    """Local view of just these objects (None: leave local view)."""
    win, area, region = view3d()
    sp = area.spaces[0]
    with bpy.context.temp_override(window=win, area=area, region=region):
        if sp.local_view:
            bpy.ops.view3d.localview(frame_selected=False)
        if names:
            bpy.ops.object.select_all(action="DESELECT")
            for n in names:
                bpy.data.objects[n].select_set(True)
            bpy.ops.view3d.localview(frame_selected=False)
            bpy.ops.object.select_all(action="DESELECT")
    redraw()


def redraw():
    bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=1)


def settle(timeout=60.0):
    """Redraw until EEVEE has finished compiling shaders (so a screenshot is not of the grey stand-ins)."""
    import time
    t = time.time()
    redraw()
    while time.time() - t < timeout:
        time.sleep(0.5)
        redraw()
        if not bpy.app.is_job_running("SHADER_COMPILATION"):
            break
    for _ in range(3):             # EEVEE converges over a few redraws
        redraw()


def screenshot(path):
    win, area, region = view3d()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.screen.screenshot_area(filepath=path)
