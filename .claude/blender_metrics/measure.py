"""Measure the open .blend: facts only (counts), never a verdict. Depends on bpy and numpy only.

Per mesh object, on the evaluated mesh (what is rendered):
  verts / faces / base_verts (the mesh before modifiers),
  boundary     edges with one face (holes, open sheets),
  nonmanifold  edges with three faces or more,
  flipped      edges whose two faces run along them the same way (normals not consistent),
  inverted     closed islands (no boundary / nonmanifold / flipped edge) with a negative volume (inside out),
  no_material  faces whose material slot is missing or empty (in an object that has slots),
  unassigned   1 for an object with no material slot at all (not given its materials yet: not a defect).
Per material in use: its node count. Missing images: image files in use that are not on disk.
Objects are grouped by their top-level collection.

As a function (inside Blender):   import measure; r = measure.measure(); measure.store(r, state_dir)
From the command line (background, never saves):
    blender -b --factory-startup <file.blend> --python measure.py -- <state_dir>
"""
import datetime
import json
import os
import sys
import time

import bpy
import numpy as np


def _top_collections(scene):
    top = {}
    for coll in scene.collection.children:
        for ob in coll.all_objects:
            top.setdefault(ob.name, coll.name)
    return top


def _labels(n, a, b):
    """Connected components of n vertices joined by the edges (a, b): the smallest vertex index of each."""
    lab = np.arange(n)
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        while True:                                         # pointer jumping
            nxt = new[new]
            if np.array_equal(nxt, new):
                break
            new = nxt
        if np.array_equal(new, lab):
            return lab
        lab = new


def mesh_counts(me):
    """Counts for one mesh (in its own space: Blender draws a mirrored object with its faces turned back
    the right way, so the object's transform does not change what is inside out)."""
    nv, nl, np_ = len(me.vertices), len(me.loops), len(me.polygons)
    out = {"verts": nv, "faces": np_, "boundary": 0, "nonmanifold": 0, "flipped": 0, "inverted": 0,
           "islands": 0, "closed_islands": 0}
    if not np_:
        return out
    co = np.empty(nv * 3, "f8")
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lv = np.empty(nl, "i8")
    me.loops.foreach_get("vertex_index", lv)
    start = np.empty(np_, "i8")
    me.polygons.foreach_get("loop_start", start)
    total = np.empty(np_, "i8")
    me.polygons.foreach_get("loop_total", total)

    poly = np.repeat(np.arange(np_), total)                 # the face of each loop
    s, t = start[poly], total[poly]
    nxt = s + (np.arange(nl) - s + 1) % t                   # the next loop round the same face
    a, b = lv, lv[nxt]
    ok = a != b
    a, b = a[ok], b[ok]
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    key, inv, cnt = np.unique(lo * nv + hi, return_inverse=True, return_counts=True)
    fwd = np.bincount(inv, weights=(a < b), minlength=len(key))
    boundary = cnt == 1
    nonman = cnt > 2
    flipped = (cnt == 2) & ((fwd == 0) | (fwd == 2))
    out["boundary"], out["nonmanifold"], out["flipped"] = int(boundary.sum()), int(nonman.sum()), int(flipped.sum())

    elo, ehi = key // nv, key % nv
    lab = _labels(nv, elo, ehi)
    used = np.unique(lab[lv])
    out["islands"] = len(used)
    bad = np.zeros(nv, bool)
    bad[lab[elo[boundary | nonman | flipped]]] = True
    # signed volume per island: a fan of triangles over each face, from its first corner
    k = np.arange(nl) - s
    fan = (k >= 1) & (k <= t - 2)
    p0, p1, p2 = co[lv[s[fan]]], co[lv[fan]], co[lv[nxt[fan]]]
    vol = np.einsum("ij,ij->i", p0, np.cross(p1, p2)) / 6.0
    isl_vol = np.bincount(lab[lv[s[fan]]], weights=vol, minlength=nv)
    closed = used[~bad[used]]
    out["closed_islands"] = len(closed)
    out["inverted"] = int((isl_vol[closed] < -1e-12).sum())
    return out


def _no_material_faces(ob, me):
    """Faces of an object with material slots whose slot is missing or empty (an object without any slot
    has not been given its materials yet: counted apart, as unassigned)."""
    slots = ob.material_slots
    if not len(me.polygons) or not slots:
        return 0
    mi = np.empty(len(me.polygons), "i8")
    me.polygons.foreach_get("material_index", mi)
    empty = np.array([s.material is None for s in slots] + [True])
    return int(empty[np.minimum(mi, len(slots))].sum())


def _image_missing(img):
    if img.packed_file or img.source not in ("FILE", "SEQUENCE", "TILED") or not img.filepath:
        return False
    path = bpy.path.abspath(img.filepath, library=img.library).replace("<UDIM>", "1001")
    return not os.path.exists(path)


def measure():
    t0 = time.time()
    scene = bpy.context.scene
    dg = bpy.context.evaluated_depsgraph_get()
    top = _top_collections(scene)
    objects = {}
    for ob in scene.objects:
        if ob.type != "MESH":
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        d = mesh_counts(me)
        d["no_material"] = _no_material_faces(ev, me)
        d["unassigned"] = int(bool(len(me.polygons)) and not ev.material_slots)
        ev.to_mesh_clear()
        d["base_verts"] = len(ob.data.vertices)
        d["collection"] = top.get(ob.name, "(Scene Collection)")
        objects[ob.name] = d
    materials = {m.name: {"nodes": len(m.node_tree.nodes) if m.node_tree else 0}
                 for m in bpy.data.materials if m.users}
    missing = sorted("%s: %s" % (i.name, i.filepath) for i in bpy.data.images if i.users and _image_missing(i))
    return {"time": datetime.datetime.now().isoformat(timespec="seconds"), "file": bpy.data.filepath,
            "seconds": round(time.time() - t0, 2), "objects": objects, "materials": materials,
            "missing_images": missing}


def store(result, state_dir):
    """Write state_dir/metrics.json; the one before becomes metrics_prev.json."""
    os.makedirs(state_dir, exist_ok=True)
    cur, prev = os.path.join(state_dir, "metrics.json"), os.path.join(state_dir, "metrics_prev.json")
    if os.path.exists(cur):
        os.replace(cur, prev)
    with open(cur, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1, sort_keys=True)
    return cur


if __name__ == "__main__":
    state = sys.argv[sys.argv.index("--") + 1]
    try:
        store(measure(), state)
    except Exception:
        import traceback
        os.makedirs(state, exist_ok=True)
        with open(os.path.join(state, "measure_error.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
