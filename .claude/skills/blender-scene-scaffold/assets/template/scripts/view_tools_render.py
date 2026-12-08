"""Small Cycles test stills of the scene from a viewpoint (for the lighting stage; the viewport screenshot of a
Cycles preview can come back stale). The scene's camera and render settings are put back afterwards.
    import view_tools_render as vr; vr.still(path, eye, tgt, lens=35)
"""
import bpy
from mathutils import Matrix, Vector


def still(path, eye, tgt, lens=35, size=(640, 400), samples=64):
    scn = bpy.context.scene
    r = scn.render
    cam = bpy.data.objects.new("TMP_Cam", bpy.data.cameras.new("TMP_Cam"))
    scn.collection.objects.link(cam)
    eye, tgt = Vector(eye), Vector(tgt)
    f = (tgt - eye).normalized()
    x = f.cross(Vector((0, 0, 1))).normalized()
    cam.matrix_world = Matrix.Translation(eye) @ Matrix((x, x.cross(f), -f)).transposed().to_4x4()
    cam.data.lens = lens
    cam.data.clip_start = 0.02
    old = (scn.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, scn.cycles.samples, r.filepath)
    # timeline markers can bind cameras: a render then switches the scene's camera to the marker's at the
    # current frame, whatever scn.camera says. Unbind them for the render, then bind back
    bound = [(m, m.camera) for m in scn.timeline_markers if m.camera is not None]
    try:
        for m, _ in bound:
            m.camera = None
        scn.camera = cam
        r.resolution_x, r.resolution_y = size
        r.resolution_percentage = 100
        scn.cycles.samples = samples
        r.filepath = path
        bpy.ops.render.render(write_still=True)
    finally:
        for m, c in bound:
            m.camera = c
        scn.camera, r.resolution_x, r.resolution_y, r.resolution_percentage, scn.cycles.samples, r.filepath = old
        cd = cam.data
        bpy.data.objects.remove(cam)
        bpy.data.cameras.remove(cd)
    return path
