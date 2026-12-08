"""The parts of the build: their order, what depends on what, building and rebuilding them."""

import importlib
import os
import sys

import bpy

import attrs
from core.env import PROJECT, log
from core.lighting import harvest_lights
from core.materials import PLACEHOLDER_MATERIALS
from core.objects import MATS
from parts.lights import part_lights


# {part name: function that builds it}, in build order. Import each part's function above.
PARTS = {
    "lights": part_lights,          # after whatever it lights
}


PART_ORDER = list(PARTS)


# {part: the parts rebuilt with it}: what stands on it, hangs from it or is placed from its shape
PART_DEPENDS = {}


def build_part(name):
    import time
    t = time.time()
    before = set(bpy.data.objects)
    PARTS[name]()
    for ob in set(bpy.data.objects) - before:
        ob["part"] = name
        attrs.write(ob)                     # the fibres' direction and a random number per piece, for the materials
    log("part %s: %.1f s" % (name, time.time() - t))


def clear_part(name):
    for ob in [o for o in bpy.data.objects if o.get("part") == name]:
        data = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Light):
                bpy.data.lights.remove(data)
            elif isinstance(data, bpy.types.Volume):
                bpy.data.volumes.remove(data)


def rebuild(*names):
    """Take the named parts (and those depending on them) out of the open file and build them again."""
    unknown = [n for n in names if n not in PARTS]
    if unknown:
        raise KeyError("unknown parts %s (parts: %s)" % (unknown, ", ".join(PART_ORDER)))
    todo, stack = set(names), list(names)
    while stack:
        for d in PART_DEPENDS.get(stack.pop(), []):
            if d not in todo:
                todo.add(d)
                stack.append(d)
    # keep the values set in the GUI (only there: a background build on the saved file would write its
    # older values over light_params.json)
    if not bpy.app.background and "lights" in todo and any(o.type == "LIGHT" for o in bpy.data.objects):
        harvest_lights()
    log("rebuild:", ", ".join(n for n in PART_ORDER if n in todo))
    for m in bpy.data.materials:
        MATS[m.name] = m
    # materials the geometry code names that the file does not have yet (added since it was built): made
    # here and filled by mats.build() once the parts are built
    new_mats = []
    for name in PLACEHOLDER_MATERIALS:
        if name not in bpy.data.materials:
            MATS[name] = bpy.data.materials.new(name)
            new_mats.append(name)
    for n in todo:
        clear_part(n)
    for n in PART_ORDER:
        if n in todo:
            build_part(n)
    used = [n for n in new_mats if bpy.data.materials[n].users]
    if used:                                    # (only=[] would build them all)
        import mats
        importlib.reload(mats)
        # building a material rebuilds its node group, which resets the group nodes of the other materials
        # sharing that group (links and values lost). Rebuild those too, then put back the values they had in
        # the file (tuned in the GUI or not)
        groups = {grp for mod in mats._modules() for k, (grp, _) in mod.MATERIALS.items() if k in used}
        siblings = {}
        for m in bpy.data.materials:
            node = m.node_tree and next((n for n in m.node_tree.nodes if n.type == "GROUP" and n.node_tree
                                         and n.node_tree.name in groups), None)
            if node is not None and m.name not in used:
                siblings[m.name] = {s.name: (tuple(s.default_value) if hasattr(s.default_value, "__len__")
                                             else s.default_value)
                                    for s in node.inputs if hasattr(s, "default_value")}
        made = mats.build(only=used + list(siblings))
        for name, vals in siblings.items():
            node = next(n for n in bpy.data.materials[name].node_tree.nodes if n.type == "GROUP")
            for k, v in vals.items():
                if k in node.inputs:
                    node.inputs[k].default_value = v
        log("new materials:", ", ".join(sorted(made)), "(rebuilt with them, values kept:",
            ", ".join(sorted(siblings)) + ")")
    if not bpy.app.background:              # (the background build measures once it has saved the file)
        return measure_scene()


def measure_scene():
    """Measure the open file with .claude/blender_metrics (counts only: holes, inside-out islands, faces
    without a material ...), log the differences from the measurement before and return them. The Stop
    hook hands the differences not yet seen to Claude."""
    tools = os.path.join(PROJECT, ".claude", "blender_metrics")
    if not os.path.isdir(tools):
        log("WARNING: no .claude/blender_metrics, the scene is not measured")
        return ""
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import measure
    import report
    importlib.reload(measure)
    importlib.reload(report)
    state = os.path.join(PROJECT, ".claude", "state")
    measure.store(measure.measure(), state)
    text, _ = report.report(report.load(os.path.join(state, "metrics_prev.json")),
                            report.load(os.path.join(state, "metrics.json")))
    log(text)
    return text
