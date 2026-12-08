"""Modelling primitives: Part (pieces of bmesh into one object), lathe, sweep, profiles, boxes."""

import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from core.objects import MATS
from core.env import R


def add_modifiers(ob, bevel=0.0, bevel_seg=3, bevel_angle=35.0, sub=0, weighted=True):
    """The modifiers every built object may carry (none of them applied: the mesh stays the low cage).
    bevel_angle None keeps Blender's default angle limit (30 deg)."""
    if bevel:
        b = ob.modifiers.new("Bevel", "BEVEL")
        b.width = bevel
        b.segments = bevel_seg
        b.limit_method = "ANGLE"
        if bevel_angle is not None:
            b.angle_limit = R(bevel_angle)
            b.harden_normals = False
    if sub:
        s = ob.modifiers.new("Subsurf", "SUBSURF")
        s.levels = sub
        s.render_levels = sub
    if weighted and not sub:
        try:
            w = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
            w.keep_sharp = True
        except Exception:
            pass


# Part.build(**PLAIN): flat shaded, no weighted normals, a two-segment bevel at Blender's default angle (long
# runs of boxes and mouldings, where weighted normals only cost time)
PLAIN = dict(smooth=None, weighted=False, bevel_seg=2, bevel_angle=None)


class Part:
    """One mesh object assembled from several bmesh pieces with per-piece materials."""

    def __init__(self, name=None):
        self.name = name
        self.bm = bmesh.new()
        self.mats = []
        self.facing = []        # (faces, test(face) -> True if it faces the right way): open sheets

    def mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def tag(self, faces, mat):
        i = self.mi(mat)
        for f in faces:
            f.material_index = i
        return faces

    def faces_out(self, faces, N, up=0.0):
        """An open moulding seen from the side N points to (and from above, by `up`)."""
        d = Vector(N) + Vector((0, 0, up))
        self.face(faces, lambda f: f.normal.dot(d) > 0)
        return faces

    def face(self, faces, test):
        """Open sheets (a moulding swept with an open profile) have no inside for recalc_face_normals to
        go by: after it, the whole sheet is turned the way most of its faces should face."""
        self.facing.append((faces, test))

    def box(self, center, size, mat, rot=(0, 0, 0)):
        M = Matrix.Translation(center) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1.0))
        res = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        self.tag(faces_of(res["verts"]), mat)

    def cyl(self, center, r, h, mat, rot=(0, 0, 0), r2=None, seg=24):
        M = Matrix.Translation(center) @ Euler(rot).to_matrix().to_4x4()
        res = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=seg,
                                    radius1=r, radius2=r if r2 is None else r2, depth=h, matrix=M)
        self.tag(faces_of(res["verts"]), mat)

    def build(self, col, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), smooth=30.0, bevel=0.0, bevel_seg=3,
              bevel_angle=35.0, sub=0, recalc=True, weighted=True, name=None):
        bm = self.bm
        name = name or self.name
        if recalc:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        else:
            recalc_closed(bm)       # open sheets keep the side they were built facing; closed pieces face out
        outward_by_volume(bm)
        for faces, test in self.facing:
            for f in faces:
                f.normal_update()
            if sum(1 if test(f) else -1 for f in faces) < 0:
                for f in faces:
                    f.normal_flip()
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for m in self.mats:
            me.materials.append(MATS[m])
        if sub:
            for p in me.polygons:
                p.use_smooth = True
        if smooth is not None:
            for p in me.polygons:
                p.use_smooth = True
            try:
                me.set_sharp_from_angle(angle=R(smooth))
            except (AttributeError, TypeError):
                pass
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = rot
        if parent is not None:
            ob.parent = parent
        add_modifiers(ob, bevel, bevel_seg, bevel_angle, sub, weighted)
        return ob


def box_object(name, size, loc, mat, collection, rot=(0, 0, 0), parent=None, bevel=0.0, seg=2, sub=0):
    """A box as an object of its own (scaled by its mesh, placed by its object)."""
    p = Part(name)
    bmesh.ops.create_cube(p.bm, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    p.tag(p.bm.faces[:], mat)
    return p.build(collection, parent, loc, rot, smooth=None, bevel=bevel, bevel_seg=seg, bevel_angle=None, sub=sub,
                   recalc=False, weighted=False)


def closed_pieces(bm):
    """The closed (watertight) connected pieces of bm, each as a list of its faces."""
    seen = set()
    for f0 in bm.faces:
        if f0 in seen:
            continue
        comp, stack, closed = [], [f0], True
        seen.add(f0)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                lf = e.link_faces
                if len(lf) != 2:
                    closed = False
                for g in lf:
                    if g not in seen:
                        seen.add(g)
                        stack.append(g)
        if closed:
            yield comp


def recalc_closed(bm):
    """Point the faces of every closed (watertight) piece outwards; leave open sheets alone."""
    faces = [f for comp in closed_pieces(bm) for f in comp]
    bmesh.ops.recalc_face_normals(bm, faces=faces)      # (each connected piece is handled on its own)


def outward_by_volume(bm):
    """Turn over every closed piece whose volume is negative (inside out). recalc_face_normals guesses the
    outside and gets a thin twisted piece wrong now and then (one carved leaf, two pieces of
    the reading lamp's rose); the sign of the enclosed volume is exact once the winding is consistent."""
    for comp in closed_pieces(bm):
        vol = 0.0
        o = comp[0].verts[0].co.copy()      # (from a point of the piece: mathutils is single precision, and a
        for f in comp:                      # small piece far from the origin loses the sign otherwise)
            c = [v.co - o for v in f.verts]
            for k in range(1, len(c) - 1):
                vol += c[0].dot(c[k].cross(c[k + 1]))
        if vol < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)


def faces_of(verts):
    fs = set()
    for v in verts:
        fs.update(v.link_faces)
    return list(fs)


def lathe(bm, prof, seg=32, M=Matrix(), radial=None):
    """Revolve a (r, z) profile around local Z. radial(k, seg) -> radius multiplier (for pleats)."""
    rings = []
    for r, z in prof:
        if r < 1e-6:
            rings.append([bm.verts.new(M @ Vector((0, 0, z)))])
        else:
            ring = []
            for k in range(seg):
                a = 2 * math.pi * k / seg
                rr = r * (radial(k, seg) if radial else 1.0)
                ring.append(bm.verts.new(M @ Vector((rr * math.cos(a), rr * math.sin(a), z))))
            rings.append(ring)
    faces = []
    for A, B in zip(rings, rings[1:]):
        if len(A) == 1 and len(B) == 1:
            continue
        for k in range(seg):
            k2 = (k + 1) % seg
            if len(A) == 1:
                vs = (A[0], B[k], B[k2])
            elif len(B) == 1:
                vs = (A[k], A[k2], B[0])
            else:
                vs = (A[k], A[k2], B[k2], B[k])
            try:
                faces.append(bm.faces.new(vs))
            except ValueError:
                pass
    return faces


def sweep(bm, path, prof, up=(0, 0, 1), closed=False, closed_prof=False, cap=True, M=Matrix()):
    """Sweep a 2D profile (a, b) along a polyline.

    a = offset along L = up x tangent (in the plane normal to `up`), b = offset along `up`.
    Corners are mitred so mouldings meet cleanly.
    """
    P = [Vector(p) for p in path]
    N = Vector(up).normalized()
    n = len(P)
    frames = []
    for i in range(n):
        if closed:
            t_in = (P[i] - P[i - 1]).normalized()
            t_out = (P[(i + 1) % n] - P[i]).normalized()
        else:
            t_in = (P[i] - P[i - 1]).normalized() if i > 0 else None
            t_out = (P[i + 1] - P[i]).normalized() if i < n - 1 else None
            t_in = t_in or t_out
            t_out = t_out or t_in
        L1 = N.cross(t_in).normalized()
        L2 = N.cross(t_out).normalized()
        L = L1 + L2
        L = L.normalized() if L.length > 1e-6 else L1
        s = 1.0 / max(0.25, L.dot(L1))
        frames.append((P[i], L * s))
    rings = [[bm.verts.new(M @ (p + L * a + N * b)) for a, b in prof] for p, L in frames]
    m = len(prof)
    faces = []
    for i in range(n if closed else n - 1):
        A, B = rings[i], rings[(i + 1) % n]
        for k in range(m if closed_prof else m - 1):
            k2 = (k + 1) % m
            faces.append(bm.faces.new((A[k], A[k2], B[k2], B[k])))
    if cap and closed_prof and not closed:
        faces.append(bm.faces.new(rings[0]))
        faces.append(bm.faces.new(list(reversed(rings[-1]))))
    return faces


def extrude_xz(bm, prof, y0, y1, mirror_x=False, M=Matrix()):
    """Extrude a closed (x, z) profile along +Y from y0 to y1, capped. Returns (faces, front_cap, back_cap)."""
    sx = -1.0 if mirror_x else 1.0
    pts = [(sx * x, z) for x, z in prof]
    if mirror_x:
        pts = list(reversed(pts))
    A = [bm.verts.new(M @ Vector((x, y0, z))) for x, z in pts]
    B = [bm.verts.new(M @ Vector((x, y1, z))) for x, z in pts]
    n = len(pts)
    faces = [bm.faces.new((A[k], A[(k + 1) % n], B[(k + 1) % n], B[k])) for k in range(n)]
    front = bm.faces.new(list(reversed(A)))
    back = bm.faces.new(B)
    return faces + [front, back], front, back


def add_box(bm, center, size, M=Matrix()):
    T = M @ Matrix.Translation(center) @ Matrix.Diagonal((*size, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=T)
    return faces_of(res["verts"])


def cyl_between(bm, a, b, r, seg=16, r2=None):
    a, b = Vector(a), Vector(b)
    d = b - a
    q = d.to_track_quat("Z", "Y")
    M = Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2,
                                depth=d.length, matrix=M)
    return faces_of(res["verts"])


def arc(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(R(a0 + (a1 - a0) * i / n)), cy + r * math.sin(R(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def rrect(cx, cy, hw, hh, r, n=4):
    pts = []
    for (sx, sy, a0) in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        pts += arc(cx + sx * (hw - r), cy + sy * (hh - r), r, a0, a0 + 90, n)
    return pts


def param_box(bm, us, vs, ws, fn):
    """Surface of a subdivided box whose lattice point (u, v, w) is placed by fn -> Vector.

    us/vs/ws are the lattice coordinates in [-1, 1]; values clustered near +-1 act as support loops
    so Subdivision Surface keeps edges tight there.
    """
    nu, nv, nw = len(us), len(vs), len(ws)
    V = {}

    def vt(i, j, k):
        key = (i, j, k)
        if key not in V:
            V[key] = bm.verts.new(fn(us[i], vs[j], ws[k]))
        return V[key]

    faces = []

    def quad(a, b, c, d):
        try:
            faces.append(bm.faces.new((a, b, c, d)))
        except ValueError:
            pass

    for i in range(nu - 1):
        for j in range(nv - 1):
            for k in (0, nw - 1):
                quad(vt(i, j, k), vt(i + 1, j, k), vt(i + 1, j + 1, k), vt(i, j + 1, k))
    for i in range(nu - 1):
        for k in range(nw - 1):
            for j in (0, nv - 1):
                quad(vt(i, j, k), vt(i + 1, j, k), vt(i + 1, j, k + 1), vt(i, j, k + 1))
    for j in range(nv - 1):
        for k in range(nw - 1):
            for i in (0, nu - 1):
                quad(vt(i, j, k), vt(i, j + 1, k), vt(i, j + 1, k + 1), vt(i, j, k + 1))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def post(bm, a, b, s0, s1=None, chamfer_in=None):
    """Square-section post from a to b, optionally tapering from s0 to s1."""
    a, b = Vector(a), Vector(b)
    d = b - a
    M = Matrix.Translation(a) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    s1 = s0 if s1 is None else s1

    def fn(u, v, w):
        t = (w + 1) / 2
        s = s0 + (s1 - s0) * t
        return M @ Vector((u * s / 2, v * s / 2, t * d.length))

    return param_box(bm, [-1, 1], [-1, 1], [-1, -0.5, 0, 0.5, 1], fn)


def spread(n, k=1.0):
    """n lattice values in [-1, 1], slightly denser towards both ends."""
    return [math.copysign(abs(-1 + 2 * i / (n - 1)) ** k, -1 + 2 * i / (n - 1)) for i in range(n)]


def plate(bm, M, r=0.17):
    prof = [(0.0, 0.0), (r * 0.55, 0.0), (r * 0.6, 0.006), (r * 0.9, 0.016), (r * 0.98, 0.02), (r, 0.024),
            (r * 0.99, 0.027), (r * 0.9, 0.022), (r * 0.6, 0.011), (0.0, 0.01)]
    return lathe(bm, prof, 56, M)


def smooth01(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def spline_fn(pts):
    """t in [0, 1] -> (u, v) on a Catmull-Rom spline through pts."""
    n = len(pts) - 1

    def p(t):
        x = min(max(t, 0.0), 1.0) * n
        i = min(int(x), n - 1)
        f = x - i
        p0, p1, p2, p3 = pts[max(i - 1, 0)], pts[i], pts[i + 1], pts[min(i + 2, n)]
        return tuple(0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (3 * b - a - 3 * c + d) * f ** 3)
                     for a, b, c, d in zip(p0, p1, p2, p3))
    return p


def circle_prof(r, n=8):
    return [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def radial_path(rz_pts, ang, n=32):
    """(r, z) control points in the vertical plane at angle ang -> smooth 3D path."""
    f = spline_fn(rz_pts)
    ca, sa = math.cos(ang), math.sin(ang)
    return [Vector((r * ca, r * sa, z)) for r, z in (f(i / n) for i in range(n + 1))]


def spiral_rz(c, r0, r1, a0, turns, n=24):
    return [(c[0] + (r0 + (r1 - r0) * i / n) * math.cos(a0 + 2 * math.pi * turns * i / n),
             c[1] + (r0 + (r1 - r0) * i / n) * math.sin(a0 + 2 * math.pi * turns * i / n)) for i in range(n + 1)]


def square_lathe(bm, prof, M=Matrix()):
    """Like lathe, but each (half width, z) ring is a square: a moulded square plinth."""
    rings = []
    for hw, z in prof:
        if hw < 1e-6:
            rings.append([bm.verts.new(M @ Vector((0, 0, z)))])
        else:
            rings.append([bm.verts.new(M @ Vector((hw * sx, hw * sy, z)))
                          for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
    faces = []
    for A, B in zip(rings, rings[1:]):
        for k in range(4):
            k2 = (k + 1) % 4
            if len(A) == 1:
                faces.append(bm.faces.new((A[0], B[k], B[k2])))
            elif len(B) == 1:
                faces.append(bm.faces.new((A[k], A[k2], B[0])))
            else:
                faces.append(bm.faces.new((A[k], A[k2], B[k2], B[k])))
    return faces


def wall_matrix(origin, u_dir, out_dir):
    """Local x -> u_dir, local -y -> out_dir, local z -> up."""
    x = Vector(u_dir).normalized()
    y = -Vector(out_dir).normalized()
    z = x.cross(y)
    if z.z < 0:
        x = -x
        z = -z
    M = Matrix((x, y, z)).transposed().to_4x4()
    M.translation = Vector(origin)
    return M
