"""Place loose things by simulation, keep only the result, and cache it.

- settle(): drop objects onto others with a rigid-body simulation (logs in a basket, books in a pile, stones).
- drape(): hang a cloth mesh over colliders with a cloth simulation (a throw over a chair, a tablecloth).
- gaps(): how far each object is from the nearest other surface, and whether it cuts into it (floating and
  sinking checks after placing).
- Cache: results keyed by a hash of everything the simulation starts from (meshes, placings, settings), kept
  in a JSON file, so a build runs the simulation again only when one of those changes.

Copy this file into the project's code (it imports nothing from any project). Works in the GUI and in
background Blender (blender -b). Object names must be unique; results are stored per name.
"""
import hashlib
import json
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


def _world(o):
    """World matrix from the objects' own values. matrix_world stays stale (the identity on a new object) until
    the depsgraph runs, so a key made from it would not notice that an object or its parent moved."""
    m = o.matrix_basis
    return _world(o.parent) @ o.matrix_parent_inverse @ m if o.parent else m


class Cache:
    """{key: result} in one JSON file. rebake: ignore stored results. no_sim: raise instead of simulating
    (for builds that must not start a long simulation by accident)."""

    def __init__(self, path, rebake=False, no_sim=False):
        self.path, self.rebake, self.no_sim = path, rebake, no_sim
        self.data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        self.used = set()

    @staticmethod
    def key(objs, extra):
        h = hashlib.sha1(repr(extra).encode())
        for o in objs:
            h.update(o.name.encode())
            if o.type == "MESH":
                co = np.empty(len(o.data.vertices) * 3, "f4")
                o.data.vertices.foreach_get("co", co)
                h.update(co.tobytes())
            h.update(np.array(_world(o), "f8").tobytes())
        return h.hexdigest()

    def get(self, key):
        self.used.add(key)
        value = None if self.rebake else self.data.get(key)
        if value is None and self.no_sim:
            raise RuntimeError("no cached simulation for %s (no_sim)" % key)
        return value

    def put(self, key, value):
        self.used.add(key)
        self.data[key] = value
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        json.dump(self.data, open(self.path, "w", encoding="utf-8"))

    def prune(self):
        """After a full build: drop results nothing asked for."""
        self.data = {k: v for k, v in self.data.items() if k in self.used}
        json.dump(self.data, open(self.path, "w", encoding="utf-8"))


class _Isolated:
    """A throwaway scene holding only the given objects, so stepping frames does not evaluate the whole
    scene, and operators act on it (in the GUI they follow the window's scene)."""

    def __init__(self, objs):
        self.objs = list(objs)

    def __enter__(self):
        self.scn = bpy.data.scenes.new("SimPlace")
        for o in self.objs:
            self.scn.collection.objects.link(o)
        self.vl = self.scn.view_layers[0]
        wins = bpy.context.window_manager.windows
        self.win = wins[0] if len(wins) else None
        self.old = self.win.scene if self.win else None
        if self.win:
            self.win.scene = self.scn
            self.ctx = bpy.context.temp_override(window=self.win, scene=self.scn, view_layer=self.vl)
        else:
            self.ctx = bpy.context.temp_override(scene=self.scn, view_layer=self.vl)
        self.ctx.__enter__()
        return self

    def select_only(self, o):
        for s in self.vl.objects:
            s.select_set(False)
        self.vl.objects.active = o
        o.select_set(True)

    def run(self, frames):
        self.scn.frame_start, self.scn.frame_end = 1, frames
        for f in range(1, frames + 1):
            self.scn.frame_set(f)

    def __exit__(self, *exc):
        self.ctx.__exit__(None, None, None)
        if self.win:
            self.win.scene = self.old
        for o in self.objs:
            self.scn.collection.objects.unlink(o)
        bpy.data.scenes.remove(self.scn)


def settle(active, passive, cache=None, frames=160, shapes=None, friction=0.9, mass=1.5,
           linear_damping=0.6, angular_damping=0.8, margin=0.0005):
    """Drop `active` onto `passive` and leave each active object where it comes to rest; the scene stays
    static (no rigid-body world is left behind). Passive objects collide as their bounding boxes (as convex
    hulls if the mesh is not centred on the object's origin, see _passive_shape) unless `shapes` gives another
    shape ({name: "MESH" | "CONVEX_HULL" | ...}): give the container simple boxes, not a detailed mesh. Active
    objects collide as convex hulls. Start them a little above where they will lie (a few cm), apart from each
    other: a high drop bounces and scatters them."""
    shapes = shapes or {}
    active, passive = list(active), list(passive)
    extra = ("settle", frames, sorted(shapes.items()), friction, mass, linear_damping, angular_damping, margin)
    key = Cache.key(active + passive, extra) if cache else None
    rest = cache.get(key) if cache else None
    if rest is None:
        rest = _settle(active, passive, frames, shapes, friction, mass, linear_damping, angular_damping, margin)
        if cache:
            cache.put(key, rest)
    for o in active:
        o.matrix_world = Matrix(rest[o.name])
    return rest


def _passive_shape(o):
    """Blender centres the BOX shape on the object's origin, not on the mesh: a table top modelled at its height
    with its origin on the floor would collide on the floor. Such a mesh collides as its convex hull."""
    centre = sum((Vector(c) for c in o.bound_box), Vector()) / 8
    return "BOX" if centre.length < 1e-4 else "CONVEX_HULL"


def _settle(active, passive, frames, shapes, friction, mass, ld, ad, margin):
    with _Isolated(passive + active) as iso:
        def make(o, kind, shape):
            iso.select_only(o)
            bpy.ops.rigidbody.object_add(type=kind)
            rb = o.rigid_body
            rb.collision_shape = shape
            rb.friction, rb.restitution = friction, 0.0
            rb.use_margin, rb.collision_margin = True, margin
            if kind == "ACTIVE":
                rb.mass, rb.linear_damping, rb.angular_damping = mass, ld, ad

        bpy.ops.rigidbody.world_add()
        w = iso.scn.rigidbody_world
        w.point_cache.frame_start, w.point_cache.frame_end = 1, frames
        w.substeps_per_frame, w.solver_iterations = 20, 30
        for o in passive:
            make(o, "PASSIVE", shapes.get(o.name) or _passive_shape(o))
        for o in active:
            make(o, "ACTIVE", "CONVEX_HULL")
        iso.run(frames)
        rest = {o.name: [list(r) for r in o.matrix_world] for o in active}
        for o in passive + active:
            iso.select_only(o)
            bpy.ops.rigidbody.object_remove()
        bpy.ops.rigidbody.world_remove()
    return rest


CLOTH_WOOL = dict(quality=10, mass=0.6, tension_stiffness=40.0, compression_stiffness=40.0,
                  shear_stiffness=20.0, bending_stiffness=4.0, air_damping=1.0)


def drape(cloth, colliders, cache=None, frames=90, settings=None, pin_group=None, thickness_outer=0.004,
          friction=15.0, distance_min=0.004):
    """Hang `cloth` (a mesh, e.g. a grid at ~1 cm spacing placed a little above the colliders) over
    `colliders` and replace its mesh with the resting shape; the collision and cloth modifiers are removed
    again. settings: ClothSettings values (CLOTH_WOOL is a heavy folded wool). pin_group: a vertex group that
    stays put (a curtain's heading). Add thickness and smoothing afterwards with modifiers (Solidify, Subsurf)
    so they stay adjustable."""
    settings = dict(CLOTH_WOOL, **(settings or {}))
    colliders = list(colliders)
    extra = ("drape", frames, sorted(settings.items()), pin_group, thickness_outer, friction, distance_min)
    key = Cache.key([cloth] + colliders, extra) if cache else None
    co = cache.get(key) if cache else None
    if co is None:
        co = _drape(cloth, colliders, frames, settings, pin_group, thickness_outer, friction, distance_min)
        if cache:
            cache.put(key, co)
    else:
        cloth.data.vertices.foreach_set("co", np.array(co, "f4"))
        cloth.data.update()
    return cloth


def _drape(cloth, colliders, frames, settings, pin_group, thickness_outer, friction, distance_min):
    with _Isolated([cloth] + colliders) as iso:
        for o in colliders:
            o.modifiers.new("SimPlace_Collision", "COLLISION")
            o.collision.thickness_outer = thickness_outer
            o.collision.cloth_friction = friction
        cl = cloth.modifiers.new("SimPlace_Cloth", "CLOTH")
        for k, v in settings.items():
            setattr(cl.settings, k, v)
        if pin_group:
            cl.settings.vertex_group_mass = pin_group
        cs = cl.collision_settings
        cs.distance_min, cs.collision_quality, cs.use_self_collision = distance_min, 4, False
        cl.point_cache.frame_start, cl.point_cache.frame_end = 1, frames
        iso.run(frames)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = cloth.evaluated_get(dg)
        co = np.empty(len(ev.data.vertices) * 3, "f4")
        ev.data.vertices.foreach_get("co", co)
        cloth.modifiers.remove(cl)
        for o in colliders:
            o.modifiers.remove(o.modifiers["SimPlace_Collision"])
    cloth.data.vertices.foreach_set("co", co)
    cloth.data.update()
    return co.tolist()


def _bvh(o, dg):
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    verts = [o.matrix_world @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys), verts


def gaps(objs, others):
    """For each of `objs`: {"gap": distance (m) from its nearest vertex to the nearest surface of `others`,
    "cuts": number of its faces crossing faces of the others}. A resting object has gap ~0 and few or no
    cuts; gap > a few mm means it floats, many cuts mean it sinks in. Measured on the evaluated meshes."""
    dg = bpy.context.evaluated_depsgraph_get()
    trees = {o.name: _bvh(o, dg) for o in set(objs) | set(others)}
    out = {}
    for o in objs:
        tree, verts = trees[o.name]
        best, cuts = float("inf"), 0
        for p in others:
            if p is o:
                continue
            pt = trees[p.name][0]
            for v in verts:
                hit = pt.find_nearest(v)
                if hit[0] is not None and hit[3] < best:
                    best = hit[3]
            cuts += len(tree.overlap(pt))
        out[o.name] = {"gap": round(best, 5), "cuts": cuts}
    return out
