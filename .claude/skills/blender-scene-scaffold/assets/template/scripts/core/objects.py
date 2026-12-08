"""Making objects: collections, empties, the material table MATS (filled by the build), boolean cuts."""

import bpy

from core.env import R


MATS = {}


def coll(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def empty(name, loc, rot_z, collection):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 0.2
    e.location = loc
    e.rotation_euler = (0, 0, R(rot_z))
    collection.objects.link(e)
    return e


def cut(ob, cutter):
    mod = ob.modifiers.new("Cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    cutter.hide_render = True
    cutter.display_type = "WIRE"
    cutter.visible_camera = False
