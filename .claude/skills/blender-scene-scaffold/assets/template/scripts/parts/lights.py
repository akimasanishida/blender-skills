"""Part 'lights': the scene's exposure and the lights the user made in the GUI. Add the scene's own lights here
(light_data(kind + "_Light", light_params()[kind]) and light_object() per light)."""

import bpy

from core.lighting import light_data, light_object, light_params


# Lights the user made and that something else has replaced. They carry no part tag, so a rebuild would keep them.
RETIRED_LIGHTS = []


def part_lights():
    prm = light_params()
    bpy.context.scene.view_settings.exposure = prm["exposure"]
    for n in RETIRED_LIGHTS:
        ob = bpy.data.objects.get(n)
        if ob is not None and ob.type == "LIGHT":
            ld = ob.data
            bpy.data.objects.remove(ob)
            if ld.users == 0:
                bpy.data.lights.remove(ld)
    for e in prm["extra"]:                   # the user's own lights (kept if still there)
        if e["name"] in bpy.data.objects:
            continue
        ld = light_data(e["name"], e)
        ob = light_object(e["name"], ld, e["location"], e.get("rotation", (0, 0, 0)))
        ob.scale = e.get("scale", (1, 1, 1))     # (scaling an area light in the GUI resizes it)
        ob["user_light"] = True
        ob.hide_render = ob.hide_viewport = e.get("hidden", False)
