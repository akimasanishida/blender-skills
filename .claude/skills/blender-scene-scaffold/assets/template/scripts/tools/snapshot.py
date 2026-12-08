"""Write a snapshot of a .blend (objects, meshes, materials, lights, scene) as JSON, to compare two builds.

Background Blender, never saves:
  blender -b --factory-startup --python scripts/tools/snapshot.py -- <file.blend> <out.json>
Compare two snapshots with scripts/tools/snapdiff.py.
"""
import hashlib
import json
import sys

import bpy
import numpy as np


def _r(v, n=6):
    if hasattr(v, "__len__") and not isinstance(v, str):
        return [_r(x, n) for x in v]
    return round(v, n) if isinstance(v, float) else v


def _hash(arr):
    return hashlib.sha1(np.ascontiguousarray(arr).tobytes()).hexdigest()[:16]


def mesh_info(me):
    co = np.empty(len(me.vertices) * 3, "f4")
    me.vertices.foreach_get("co", co)
    loops = np.empty(len(me.loops), "i4")
    me.loops.foreach_get("vertex_index", loops)
    mi = np.empty(len(me.polygons), "i4")
    me.polygons.foreach_get("material_index", mi)
    sm = np.empty(len(me.polygons), "?")
    me.polygons.foreach_get("use_smooth", sm)
    # every face as (its corners' coordinates from the lowest corner on, in winding order) + material + smooth,
    # sorted: the same faces facing the same way give the same hash whatever order they were made in
    pco = co.reshape(-1, 3).round(6)
    canon = []
    for p in me.polygons:
        vs = [tuple(pco[i]) for i in p.vertices]
        k = vs.index(min(vs))
        canon.append((tuple(vs[k:] + vs[:k]), p.material_index, p.use_smooth))
    canon.sort()
    pts = sorted(map(tuple, pco))
    return {"verts": len(me.vertices), "faces": len(me.polygons), "co": _hash(co), "loops": _hash(loops),
            "mat_index": _hash(mi), "smooth": _hash(sm),
            "faces_canon": hashlib.sha1(repr(canon).encode()).hexdigest()[:16],
            "points": hashlib.sha1(repr(pts).encode()).hexdigest()[:16],
            "attrs": sorted(a.name for a in me.attributes)}


def modifier_info(m):
    keys = [p.identifier for p in m.bl_rna.properties if not p.is_readonly and p.type in ("INT", "FLOAT", "BOOLEAN", "ENUM")]
    return {"type": m.type, "name": m.name, **{k: _r(getattr(m, k)) for k in keys if k not in ("show_expanded",)}}


def socket_value(s):
    if not hasattr(s, "default_value"):
        return None
    v = s.default_value
    try:
        return _r(tuple(v))
    except TypeError:
        return _r(v)


def material_info(m):
    if not m.node_tree:
        return {"nodes": 0}
    nt = m.node_tree
    # sockets by position and name (identifiers like "Socket_245" depend on how often a group was rebuilt)
    def sock(s, socks):
        return "%d:%s" % (list(socks).index(s), s.name)

    nodes = {n.name: {"type": n.bl_idname, "group": n.node_tree.name if getattr(n, "node_tree", None) else None,
                      "inputs": {sock(s, n.inputs): socket_value(s) for s in n.inputs if not s.is_linked}}
             for n in nt.nodes}
    links = sorted("%s.%s>%s.%s" % (l.from_node.name, sock(l.from_socket, l.from_node.outputs),
                                    l.to_node.name, sock(l.to_socket, l.to_node.inputs)) for l in nt.links)
    return {"nodes": nodes, "links": links, "diffuse": _r(tuple(m.diffuse_color))}


def group_info(g):
    return {"nodes": len(g.nodes), "links": len(g.links),
            "interface": [(i.item_type, getattr(i, "in_out", None), i.name) for i in g.interface.items_tree]}


def main():
    path, out = sys.argv[sys.argv.index("--") + 1:][:2]
    bpy.ops.wm.open_mainfile(filepath=path)
    dg = bpy.context.evaluated_depsgraph_get()
    objs, meshes = {}, {}
    for ob in bpy.data.objects:
        d = {"type": ob.type, "part": ob.get("part"), "parent": ob.parent.name if ob.parent else None,
             "collections": sorted(c.name for c in ob.users_collection),
             "matrix": _r([list(r) for r in ob.matrix_world], 5),
             "slots": [(s.link, s.material.name if s.material else None) for s in ob.material_slots],
             "modifiers": [modifier_info(m) for m in ob.modifiers],
             "hide_render": ob.hide_render, "hide_viewport": ob.hide_viewport,
             "props": {k: _r(ob[k]) for k in ob.keys() if isinstance(ob[k], (int, float, str))}}
        if ob.type == "MESH":
            if ob.data.name not in meshes:                 # (meshes shared by many objects: once)
                meshes[ob.data.name] = mesh_info(ob.data)
            d["mesh"] = meshes[ob.data.name]
            d["mesh_name"] = ob.data.name
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            d["evaluated_verts"] = len(me.vertices)
            co = np.empty(len(me.vertices) * 3, "f4")
            me.vertices.foreach_get("co", co)
            d["evaluated_co"] = _hash(co)
            if len(co):
                p = co.reshape(-1, 3)
                d["evaluated_bbox"] = _r(list(map(float, p.min(0))) + list(map(float, p.max(0))), 5)
            ev.to_mesh_clear()
        elif ob.type == "LIGHT":
            l = ob.data
            d["light"] = {"data": l.name, "type": l.type, "energy": _r(l.energy), "color": _r(tuple(l.color)),
                          "temperature": _r(getattr(l, "temperature", 0.0)), "radius": _r(getattr(l, "shadow_soft_size", 0.0))}
        objs[ob.name] = d
    sc = bpy.context.scene
    snap = {
        "file": path,
        "objects": objs,
        "materials": {m.name: material_info(m) for m in bpy.data.materials},
        "node_groups": {g.name: group_info(g) for g in bpy.data.node_groups},
        "collections": {c.name: sorted(o.name for o in c.objects) for c in bpy.data.collections},
        "scene": {"exposure": _r(sc.view_settings.exposure), "view": sc.view_settings.view_transform,
                  "look": sc.view_settings.look, "fps": sc.render.fps, "frame": [sc.frame_start, sc.frame_end],
                  "camera": sc.camera.name if sc.camera else None, "world": sc.world.name if sc.world else None},
        "totals": {"objects": len(bpy.data.objects), "materials": len(bpy.data.materials),
                   "meshes": len(bpy.data.meshes), "lights": len(bpy.data.lights),
                   "evaluated_verts": sum(o.get("evaluated_verts", 0) for o in objs.values())},
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
