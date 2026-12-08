"""Placeholder materials named by the geometry code and the procedural materials of scripts/mats."""

import importlib

import bpy

import attrs
from core.env import log
from core.objects import MATS


# Every material name the geometry code uses (Part.tag and the like): they start as empty placeholders, and
# scripts/mats fills those of the same name at the end of the build. A name missing here is a KeyError in MATS.
PLACEHOLDER_MATERIALS = []


def build_materials():
    for name in PLACEHOLDER_MATERIALS:
        MATS[name] = bpy.data.materials.get(name) or bpy.data.materials.new(name)


def build_new_materials(retag=False):
    """The procedural materials of scripts/mats (in place of the placeholders of the same name).

    retag: also write the attributes on every object (for a file built before they were needed); materials
    left without users are removed.
    """
    import mats
    importlib.reload(mats)
    if retag:
        for ob in bpy.data.objects:
            attrs.write(ob)
    made = mats.build()
    for m in list(bpy.data.materials):
        if m.users == 0:
            bpy.data.materials.remove(m)
    log("materials:", len(made), "built:", ", ".join(sorted(made)))
    for k, tb in mats.ERRORS.items():
        log("WARNING: material", k, "failed:\n" + tb)
