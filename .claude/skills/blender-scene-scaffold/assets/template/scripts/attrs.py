"""Geometry attributes the materials read (see mats/graph.py): `grain` and `piece` on the faces.

grain: the direction of the wood fibres, worked out from the shape. Every loose part (island) of a mesh is
one piece of wood; its fibres run along its long axis (a rail, a stile, a board, a leg), or along the axis of
a turned piece (a squat one too: a lamp's base, a cup). Faces much longer than wide (the strips of a scratch
moulding round a panel, which is one island but runs along four sides) take their own long direction when
they run a good part of the island's length (not on an object marked `grain_island_only`: a solid board
such as a table top, whose moulded ends show end grain).
piece: a random number per island, stable across rebuilds (seeded by the object's name).
"""

import zlib

import numpy as np

USE = set()     # names of the materials that read grain or piece (the attributes are written on their objects only)
# (cloth over a shape has no attribute: run the weave along the object's own axes in the material)
ELONGATED = 3.0          # a face this many times longer than wide follows its own length
LONG = 2.0               # an island is long when its first axis' variance is this many times the second's
ROUND = 1.2              # ... and turned (round about an axis) when two variances are this close


def _islands(nv, edges):
    """Union-find over the edges; returns a label per vertex (0..n-1, ordered by lowest vertex)."""
    parent = np.arange(nv)

    def find(a):
        root = a
        while parent[root] != root:
            root = parent[root]
        while parent[a] != root:
            parent[a], a = root, parent[a]
        return root

    for a, b in edges.tolist():
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb
    roots = np.array([find(i) for i in range(nv)])
    _, label = np.unique(roots, return_inverse=True)
    return label


def _canon(v):
    """Flip vectors so that their largest component is positive (fibres have no direction)."""
    i = np.abs(v).argmax(axis=-1)
    s = np.sign(np.take_along_axis(v, i[..., None], -1))
    s[s == 0] = 1
    return v * s


def write(ob):
    me = ob.data
    if ob.type != "MESH" or not len(me.polygons):
        return False
    if not any(m is not None and m.name in USE for m in me.materials):
        return False
    nv, ne, nf, nl = len(me.vertices), len(me.edges), len(me.polygons), len(me.loops)
    co = np.empty(nv * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    label = _islands(nv, ev.reshape(-1, 2))
    ni = label.max() + 1

    # island axes (PCA of the vertices)
    axis = np.zeros((ni, 3))
    span = np.zeros(ni)                            # the island's length along its first axis
    turned = np.zeros(ni, dtype=bool)
    order = np.argsort(label, kind="stable")
    starts = np.searchsorted(label[order], np.arange(ni))
    ends = np.append(starts[1:], nv)
    for k in range(ni):
        p = co[order[starts[k]:ends[k]]]
        if len(p) < 3:
            axis[k] = (0, 0, 1)
            continue
        w, v = np.linalg.eigh(np.cov((p - p.mean(0)).T) + np.eye(3) * 1e-12)    # ascending
        l3, l2, l1 = w
        t = p @ v[:, 2]
        span[k] = t.max() - t.min()
        if l1 > LONG * l2:
            axis[k] = v[:, 2]
            turned[k] = l2 < ROUND * l3            # a turned leg / spindle
        elif l1 < ROUND * l2 and l2 > 1.3 * l3:    # squat and round: a turned base, a dish
            axis[k] = v[:, 0]
            turned[k] = True
        else:
            axis[k] = v[:, 2]

    # faces: their own long direction and how elongated they are
    ls = np.empty(nf, dtype=np.int64)
    lt = np.empty(nf, dtype=np.int64)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    lv = np.empty(nl, dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    nrm = np.empty(nf * 3)
    me.polygons.foreach_get("normal", nrm)
    nrm = nrm.reshape(-1, 3)
    face_of = np.repeat(np.arange(nf), lt)
    nxt = np.arange(nl) + 1
    nxt[ls + lt - 1] = ls
    e = co[lv[nxt]] - co[lv]
    el = np.linalg.norm(e, axis=1)
    emax = np.maximum.reduceat(el, ls)
    cand = np.flatnonzero(el >= emax[face_of] - 1e-12)
    _, first = np.unique(face_of[cand], return_index=True)
    d = e[cand[first]] / np.maximum(emax, 1e-12)[:, None]
    q = np.cross(nrm, d)
    pd = np.einsum("ij,ij->i", co[lv], d[face_of])
    pq = np.einsum("ij,ij->i", co[lv], q[face_of])
    ext_d = np.maximum.reduceat(pd, ls) - np.minimum.reduceat(pd, ls)
    ext_q = np.maximum.reduceat(pq, ls) - np.minimum.reduceat(pq, ls)
    flab = label[lv[ls]]
    # (only faces running a good part of the island's length: a board's end face is long and thin too)
    own = (ext_d > ELONGATED * np.maximum(ext_q, 1e-9)) & (ext_d > 0.5 * span[flab]) & ~turned[flab]
    if ob.get("grain_island_only"):        # one solid board: its moulded ends show end grain (a table top)
        own[:] = False
    grain = np.where(own[:, None], d, axis[flab])
    grain = _canon(grain)

    rng = np.random.default_rng(zlib.crc32(ob.name.encode()))
    piece = rng.random(ni)[flab]

    for name, kind, data in (("grain", "FLOAT_VECTOR", grain.ravel()), ("piece", "FLOAT", piece)):
        if name in me.attributes:
            me.attributes.remove(me.attributes[name])
        a = me.attributes.new(name, kind, "FACE")
        a.data.foreach_set("vector" if kind == "FLOAT_VECTOR" else "value", data.astype(np.float32))
    return True
