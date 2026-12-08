"""Build the scene part by part (scripts/core/registry.py): each part is one file in scripts/parts/, which imports
only scripts/core/.

Usage (background):
  blender -b --python scripts/build_scene.py -- [--only part1,part2] [--no-sim] [--rebake]
In the GUI (MCP): importlib.reload(build_scene); build_scene.rebuild("part1")
"""
import argparse
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _fresh_modules():
    """Forget the build's modules so the imports below load the files as they are now (re-running this
    script, or importlib.reload(build_scene) in a live Blender session, picks up every edit)."""
    for name in list(sys.modules):
        if name in ("core", "parts", "attrs", "mats", "sim_place") or name.startswith(("core.", "parts.", "mats.")):
            del sys.modules[name]


_fresh_modules()

import bpy  # noqa: E402

from core import sim  # noqa: E402
from core.env import LOG, PROJECT, log  # noqa: E402
from core.lighting import harvest_lights  # noqa: E402,F401  (for the GUI)
from core.materials import build_materials, build_new_materials  # noqa: E402
from core.registry import PART_ORDER, build_part, measure_scene, rebuild  # noqa: E402
from core.render import build_world_camera, harvest_render, setup_render  # noqa: E402,F401


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", default="")
    ap.add_argument("--samples", type=int, default=None, help="(default: render_params.json)")
    ap.add_argument("--percent", type=int, default=50)
    ap.add_argument("--exposure", type=float, default=None)
    ap.add_argument("--save", default=os.path.join(PROJECT, "{{SCENE}}.blend"))
    ap.add_argument("--only", default="", help="rebuild these parts on the saved file: " + ",".join(PART_ORDER))
    ap.add_argument("--rebake", action="store_true", help="run the simulations again instead of using bake/")
    ap.add_argument("--no-sim", action="store_true", help="stop instead of running a simulation not in bake/")
    args = ap.parse_args(argv)

    open(LOG, "w").close() if os.path.exists(LOG) else None
    log("Blender", bpy.app.version_string)

    sim.REBAKE = args.rebake
    sim.NO_SIM = args.no_sim
    if args.only:
        # rebuild the named parts on the saved file and save it again
        bpy.ops.wm.open_mainfile(filepath=args.save)
        names = [n for n in args.only.split(",") if n != "materials"]
        if names:
            rebuild(*names)
        if "materials" in args.only.split(","):
            build_new_materials(retag=True)
        bpy.ops.wm.save_as_mainfile(filepath=args.save)
        log("saved", args.save)
        measure_scene()
        log("DONE")
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)

    build_materials()
    for name in PART_ORDER:
        build_part(name)
    sim.prune()
    build_new_materials()
    build_world_camera()
    setup_render(args)

    bpy.ops.wm.save_as_mainfile(filepath=args.save)
    log("saved", args.save)
    measure_scene()
    if args.render:
        path = args.render if os.path.isabs(args.render) else os.path.join(PROJECT, args.render)
        bpy.context.scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        log("rendered", path)
    log("DONE")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log(traceback.format_exc())
        raise
