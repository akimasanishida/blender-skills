"""Light values (scripts/light_params.json), making lights, and reading them back from the GUI."""

import json
import math
import os

import bpy

from core.env import PROJECT
from core.objects import coll


# The values are kept in scripts/light_params.json: the user sets them in the GUI and harvest_lights() writes
# them back. One light datablock per kind of light ("<kind>_Light"), shared by all its objects, so changing one
# changes the kind. Lights the user adds in the GUI (no "part" tag) are written to "extra" and made again by
# part "lights".
LIGHT_PARAMS = os.path.join(PROJECT, "scripts", "light_params.json")


# {kind: {"type": "POINT" | "SPOT" | "AREA" | "SUN", "energy": W, "temperature": K or "color": (r, g, b),
#         "radius": m (POINT, SPOT) or "shape", "size": (x, y) (AREA)}}
LIGHT_DEFAULTS = {
    "exposure": 0.0,        # the scene's Color Management exposure (0: no change)
}


def light_params():
    p = {k: dict(v) if isinstance(v, dict) else v for k, v in LIGHT_DEFAULTS.items()}
    if os.path.exists(LIGHT_PARAMS):
        saved = json.load(open(LIGHT_PARAMS, encoding="utf-8"))
        for k, v in saved.items():
            if isinstance(v, dict):
                p.setdefault(k, {}).update(v)
            else:                                 # "extra" (a list), "exposure" (a number)
                p[k] = v
    p.setdefault("extra", [])
    return p


def light_data(name, prm):
    ld = bpy.data.lights.get(name)
    if ld is None or ld.type != prm["type"]:
        ld = bpy.data.lights.new(name, prm["type"])
    ld.energy = prm["energy"]
    if "temperature" in prm:
        ld.use_temperature = True
        ld.temperature = prm["temperature"]
        ld.color = (1, 1, 1)
    else:
        ld.use_temperature = False
        ld.color = prm["color"]
    if prm["type"] == "AREA":
        ld.shape = prm.get("shape", "RECTANGLE")
        ld.size, ld.size_y = prm["size"]
    elif prm["type"] != "SUN":
        ld.shadow_soft_size = prm.get("radius", 0.01)
    if prm["type"] == "SPOT":
        ld.spot_size = prm.get("spot_size", math.radians(45))
        ld.spot_blend = prm.get("spot_blend", 0.15)
    return ld


def light_object(name, ld, loc, rot=(0, 0, 0)):
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_euler = rot
    coll("Lights").objects.link(ob)
    return ob


def _values(ld):
    v = {"type": ld.type, "energy": round(ld.energy, 4)}
    if ld.use_temperature:
        v["temperature"] = round(ld.temperature, 1)
    else:
        v["color"] = [round(c, 4) for c in ld.color]
    if ld.type == "AREA":
        v["shape"] = ld.shape
        v["size"] = [round(ld.size, 4), round(ld.size_y, 4)]
    elif ld.type != "SUN":
        v["radius"] = round(ld.shadow_soft_size, 4)
    if ld.type == "SPOT":
        v["spot_size"] = round(ld.spot_size, 5)
        v["spot_blend"] = round(ld.spot_blend, 4)
    return v


def harvest_lights():
    """Write the lights' values as set in the GUI back to light_params.json: each kind's shared datablock,
    the exposure, and the lights the user made (no "part" tag) as "extra"."""
    out = {}
    if os.path.exists(LIGHT_PARAMS):
        out = json.load(open(LIGHT_PARAMS, encoding="utf-8"))
    for kind, prm in LIGHT_DEFAULTS.items():
        ld = bpy.data.lights.get(kind + "_Light") if isinstance(prm, dict) else None
        if ld is not None:
            out[kind] = _values(ld)
    out["exposure"] = round(bpy.context.scene.view_settings.exposure, 4)
    extra = []
    for ob in bpy.data.objects:
        # the user's lights: made in the GUI (no part), or made again from "extra" by a build
        if ob.type == "LIGHT" and (ob.get("part") is None or ob.get("user_light")):
            v = _values(ob.data)
            v.update(name=ob.name, location=[round(c, 4) for c in ob.location],
                     rotation=[round(c, 5) for c in ob.rotation_euler],
                     scale=[round(c, 5) for c in ob.scale],
                     hidden=bool(ob.hide_render or ob.hide_viewport or ob.hide_get()))
            extra.append(v)
    out["extra"] = sorted(extra, key=lambda v: v["name"])
    json.dump(out, open(LIGHT_PARAMS, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return out
