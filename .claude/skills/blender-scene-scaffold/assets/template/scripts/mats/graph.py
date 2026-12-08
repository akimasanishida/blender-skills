"""Shared helpers for the procedural materials.

Every material family (wood, stone, metal ...) lives in its own module in this package and
declares:

    GROUPS    = {"MG_Wood": (INPUTS, build), ...}
    MATERIALS = {"Wood_Panel": ("MG_Wood", {"Darkness": 0.8}), ...}

INPUTS is a list of parameters the user tunes in the GUI; each becomes an input socket of the node group:

    (name, kind, default, (min, max))      kind: "FLOAT" | "FACTOR" | "COLOR" | "VECTOR" | "INT"

build(g, i) fills the group: g is a G on the group's tree, i maps each input name to its group-input
socket. It returns the shader socket that leaves the group (and may return (shader, displacement)).

A material is one group node with its values set: the family's default, then the overrides in
MATERIALS, then the confirmed values in scripts/mat_params.json (the source of truth once the user has
tuned them in the GUI; harvest() writes them back).
"""

import json
import os

import bpy

PARAMS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mat_params.json")

# geometry attributes written by the build (read with g.attr)
ATTR_GRAIN = "grain"    # FLOAT_VECTOR, unit direction of the wood fibres of the piece (object space,
                        # the same space as the Object texture coordinate)
ATTR_PIECE = "piece"    # FLOAT in [0, 1): a random number per piece (board, rail ...)


def _find(sockets, key):
    if isinstance(key, int):
        return sockets[key]
    for s in sockets:
        if s.identifier == key:
            return s
    for s in sockets:
        if s.name == key and s.enabled:
            return s
    for s in sockets:
        if s.name == key:
            return s
    raise KeyError(key)


class G:
    """Tiny shader node graph helper, on a material's tree or a node group's tree."""

    def __init__(self, nt, out=None):
        self.nt = nt
        self.out = out

    @classmethod
    def material(cls, mat):
        mat.use_nodes = True
        nt = mat.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        return cls(nt, nt.nodes.new("ShaderNodeOutputMaterial"))

    def n(self, t, **kw):
        node = self.nt.nodes.new(t)
        for k, v in kw.items():
            setattr(node, k, v)
        return node

    def set(self, node, key, val):
        sock = _find(node.inputs, key)
        if isinstance(val, bpy.types.NodeSocket):
            self.nt.links.new(val, sock)
        else:
            if sock.type == "RGBA" and len(val) == 3:
                val = (*val, 1.0)
            sock.default_value = val

    def link(self, a, b):
        self.nt.links.new(a, b)

    # -- maths
    def math(self, op, a, b=0.0, c=None, clamp=False):
        node = self.n("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.set(node, 0, a)
        self.set(node, 1, b)
        if c is not None:
            self.set(node, 2, c)
        return node.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        """Vector math; returns the Vector output (or Value for DOT_PRODUCT / LENGTH / DISTANCE)."""
        node = self.n("ShaderNodeVectorMath", operation=op)
        self.set(node, 0, a)
        if b is not None:
            self.set(node, 1, b)
        if scale is not None:
            self.set(node, "Scale", scale)
        return node.outputs["Value"] if op in {"DOT_PRODUCT", "LENGTH", "DISTANCE"} else node.outputs["Vector"]

    def map_range(self, v, a0, a1, b0=0.0, b1=1.0, clamp=True, interp="LINEAR"):
        node = self.n("ShaderNodeMapRange", interpolation_type=interp, clamp=clamp)
        for k, x in (("Value", v), ("From Min", a0), ("From Max", a1), ("To Min", b0), ("To Max", b1)):
            self.set(node, k, x)
        return node.outputs["Result"]

    def xyz(self, vec):
        s = self.n("ShaderNodeSeparateXYZ")
        self.set(s, "Vector", vec)
        return s.outputs["X"], s.outputs["Y"], s.outputs["Z"]

    def combine(self, x=0.0, y=0.0, z=0.0):
        c = self.n("ShaderNodeCombineXYZ")
        self.set(c, "X", x)
        self.set(c, "Y", y)
        self.set(c, "Z", z)
        return c.outputs[0]

    # -- colour
    def mix(self, fac, a, b, blend="MIX"):
        node = self.n("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.set(node, "Factor_Float", fac)
        self.set(node, "A_Color", a)
        self.set(node, "B_Color", b)
        return _find(node.outputs, "Result_Color")

    def mul_color(self, fac, a, b):
        return self.mix(fac, a, b, "MULTIPLY")

    def mixf(self, fac, a, b):
        node = self.n("ShaderNodeMix", data_type="FLOAT")
        self.set(node, "Factor_Float", fac)
        self.set(node, "A_Float", a)
        self.set(node, "B_Float", b)
        return _find(node.outputs, "Result_Float")

    def hsv(self, color, hue=0.5, sat=1.0, val=1.0, fac=1.0):
        node = self.n("ShaderNodeHueSaturation")
        for k, x in (("Hue", hue), ("Saturation", sat), ("Value", val), ("Fac", fac), ("Color", color)):
            self.set(node, k, x)
        return node.outputs["Color"]

    def ramp(self, fac, stops, interp="LINEAR"):
        r = self.n("ShaderNodeValToRGB")
        self.set(r, "Fac", fac)
        el = r.color_ramp.elements
        while len(el) < len(stops):
            el.new(0.5)
        for e, (p, c) in zip(el, stops):
            e.position = p
            e.color = (*c, 1.0) if len(c) == 3 else c
        r.color_ramp.interpolation = interp
        return r

    # -- coordinates and geometry
    def coord(self, kind="Object"):
        return self.n("ShaderNodeTexCoord").outputs[kind]

    def geometry(self, out="Position"):
        return self.n("ShaderNodeNewGeometry").outputs[out]

    def attr(self, name, out="Vector"):
        """A geometry attribute (see ATTR_GRAIN / ATTR_PIECE); out is "Vector", "Fac", "Color" or "Alpha"."""
        a = self.n("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name)
        return a.outputs[out]

    def scene_time(self, name="Time s"):
        """The scene's time in seconds (frame / fps), a Value node kept so by a driver on this tree.

        The expression is a simple one, which runs with Python scripts disabled too. The time counts from
        frame 0; motion blur's subframes are included (the driver's `frame`).
        """
        v = self.n("ShaderNodeValue")
        v.name = v.label = name
        fc = self.nt.driver_add('nodes["%s"].outputs[0].default_value' % name)
        drv = fc.driver
        drv.type = "SCRIPTED"
        for var_name, path in (("fps", "render.fps"), ("fb", "render.fps_base")):
            var = drv.variables.new()
            var.name = var_name
            var.targets[0].id_type = "SCENE"
            var.targets[0].id = bpy.context.scene
            var.targets[0].data_path = path
        drv.expression = "frame * fb / fps"
        return v.outputs[0]

    def object_random(self):
        return self.n("ShaderNodeObjectInfo").outputs["Random"]

    def mapping(self, vec, scale=(1, 1, 1), rot=(0, 0, 0), loc=(0, 0, 0)):
        m = self.n("ShaderNodeMapping")
        self.set(m, "Vector", vec)
        for k, v in (("Scale", scale), ("Rotation", rot), ("Location", loc)):
            self.set(m, k, v)
        return m.outputs["Vector"]

    # -- textures (every argument may be a value or a socket)
    def noise(self, vec, scale=5.0, detail=4.0, rough=0.5, distortion=0.0, dims="3D", w=None):
        t = self.n("ShaderNodeTexNoise", noise_dimensions=dims)
        self.set(t, "Vector", vec)
        for k, v in (("Scale", scale), ("Detail", detail), ("Roughness", rough), ("Distortion", distortion)):
            self.set(t, k, v)
        if w is not None:
            self.set(t, "W", w)
        return t

    def voronoi(self, vec, scale=5.0, rand=1.0, feature="F1", metric="EUCLIDEAN", dims="3D", w=None):
        t = self.n("ShaderNodeTexVoronoi", feature=feature, distance=metric, voronoi_dimensions=dims)
        self.set(t, "Vector", vec)
        self.set(t, "Scale", scale)
        self.set(t, "Randomness", rand)
        if w is not None:
            self.set(t, "W", w)
        return t

    def wave(self, vec, scale=5.0, distortion=0.0, detail=2.0, kind="BANDS", direction="X", profile="SIN"):
        t = self.n("ShaderNodeTexWave", wave_type=kind, bands_direction=direction, wave_profile=profile)
        self.set(t, "Vector", vec)
        for k, v in (("Scale", scale), ("Distortion", distortion), ("Detail", detail)):
            self.set(t, k, v)
        return t

    def white_noise(self, vec, dims="3D"):
        t = self.n("ShaderNodeTexWhiteNoise", noise_dimensions=dims)
        self.set(t, "Vector", vec)
        return t

    # -- surface
    def bump(self, height, strength=0.2, distance=0.01, normal=None):
        b = self.n("ShaderNodeBump")
        self.set(b, "Height", height)
        self.set(b, "Strength", strength)
        self.set(b, "Distance", distance)
        if normal is not None:
            self.set(b, "Normal", normal)
        return b.outputs["Normal"]

    def bsdf(self, **inputs):
        """Principled BSDF; keyword names use "_" for spaces (Base_Color, Coat_Weight ...)."""
        p = self.n("ShaderNodeBsdfPrincipled")
        for k, v in inputs.items():
            self.set(p, k.replace("_", " "), v)
        return p.outputs["BSDF"]

    def mix_shader(self, fac, a, b):
        m = self.n("ShaderNodeMixShader")
        self.set(m, 0, fac)
        self.link(a, m.inputs[1])
        self.link(b, m.inputs[2])
        return m.outputs[0]

    def image(self, path, vec=None, colorspace="sRGB", extension="REPEAT", interp="Linear"):
        if os.path.exists(path):
            img = bpy.data.images.load(path, check_existing=True)
        else:                               # not chosen yet: a grey stand-in under the file's name
            name = os.path.basename(path)
            img = bpy.data.images.get(name) or bpy.data.images.new(name, 16, 16)
            img.generated_color = (0.5, 0.5, 0.5, 1.0)
        img.colorspace_settings.name = colorspace
        t = self.n("ShaderNodeTexImage", extension=extension, interpolation=interp)
        t.image = img
        if vec is not None:
            self.set(t, "Vector", vec)
        return t

    def output(self, shader, displacement=None):
        self.link(shader, self.out.inputs["Surface"])
        if displacement is not None:
            self.link(displacement, self.out.inputs["Displacement"])


# --------------------------------------------------------------------------- groups and materials

_SOCKET = {"FLOAT": "NodeSocketFloat", "FACTOR": "NodeSocketFloat", "COLOR": "NodeSocketColor",
           "VECTOR": "NodeSocketVector", "INT": "NodeSocketInt"}


def build_group(name, inputs, build):
    """(Re)build node group `name` in place, so materials using it keep their link."""
    ng = bpy.data.node_groups.get(name) or bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.nodes.clear()
    # Clearing the interface removes the sockets of every group node using it: the other materials of the
    # group would lose their link to the output and their values. Keep the sockets when they are unchanged.
    want = [(p, "INPUT", _SOCKET[k]) for p, k, _, _ in inputs] + [
        ("Shader", "OUTPUT", "NodeSocketShader"), ("Displacement", "OUTPUT", "NodeSocketVector")]
    have = [(s.name, s.in_out, s.socket_type) for s in ng.interface.items_tree if s.item_type == "SOCKET"]
    if sorted(have, key=lambda t: t[1]) != sorted(want, key=lambda t: t[1]):   # (Blender lists outputs first)
        ng.interface.clear()
        for p, io, st in want:
            ng.interface.new_socket(p, in_out=io, socket_type=st)
    if ng.animation_data:                   # drivers of the old nodes (G.scene_time) would dangle
        for fc in list(ng.animation_data.drivers):
            ng.animation_data.drivers.remove(fc)
    socks = {s.name: s for s in ng.interface.items_tree if s.item_type == "SOCKET" and s.in_out == "INPUT"}
    for pname, kind, default, rng in inputs:
        s = socks[pname]
        if kind == "FACTOR":
            s.subtype = "FACTOR"
        if kind == "COLOR" and len(default) == 3:
            default = (*default, 1.0)
        s.default_value = default
        if rng is not None:
            s.min_value, s.max_value = rng
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    g = G(ng)
    i = {pname: gi.outputs[pname] for pname, _, _, _ in inputs}
    res = build(g, i)
    shader, disp = res if isinstance(res, tuple) else (res, None)
    g.link(shader, go.inputs["Shader"])
    if disp is not None:
        g.link(disp, go.inputs["Displacement"])
    tidy(ng)
    return ng


def load_params():
    if os.path.exists(PARAMS):
        with open(PARAMS, encoding="utf-8") as f:
            return json.load(f)
    return {}


def build_material(name, group, values, confirmed=None):
    """(Re)build material `name` as one node of `group` (keeps the material datablock and its users)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    g = G.material(mat)
    node = g.n("ShaderNodeGroup")
    node.node_tree = bpy.data.node_groups[group]
    node.name = node.label = group
    node.width = 260
    node.location = (-320, 0)
    vals = dict(values)
    vals.update(confirmed or {})
    for k, v in vals.items():
        if k in node.inputs:
            g.set(node, k, tuple(v) if isinstance(v, list) else v)
    g.output(node.outputs["Shader"], node.outputs["Displacement"] if disp_linked(group) else None)
    mat.displacement_method = "BUMP"
    # glass: EEVEE only refracts what is behind it with raytraced refraction on (Cycles ignores this)
    if _transmits(bpy.data.node_groups[group]):
        mat.surface_render_method = "DITHERED"
        mat.use_raytrace_refraction = True
        mat.thickness_mode = "SLAB"
    # the solid view's colour: "_solid" in the material's values, else the group's first colour input
    first = next((s for s in node.inputs if s.type == "RGBA"), None)
    if "_solid" in vals:
        mat.diffuse_color = (*vals["_solid"][:3], 1.0)
    elif first is not None:
        mat.diffuse_color = (*first.default_value[:3], 1.0)
    return mat


def _transmits(ng):
    for n in ng.nodes:
        if n.type == "BSDF_PRINCIPLED":
            s = n.inputs["Transmission Weight"]
            if s.is_linked or s.default_value > 0.0:
                return True
        elif n.type in ("BSDF_GLASS", "BSDF_REFRACTION"):
            return True
        elif n.type == "GROUP" and n.node_tree and _transmits(n.node_tree):
            return True
    return False


def disp_linked(group):
    ng = bpy.data.node_groups[group]
    go = next(n for n in ng.nodes if n.type == "GROUP_OUTPUT")
    return go.inputs["Displacement"].is_linked


def harvest(names=None):
    """Read the tuned group-node values of the materials back into mat_params.json; returns what changed."""
    data = load_params()
    changed = {}
    for mat in bpy.data.materials:
        if names and mat.name not in names or not mat.node_tree:
            continue
        node = next((n for n in mat.node_tree.nodes if n.type == "GROUP" and n.node_tree
                     and n.node_tree.name.startswith("MG_")), None)
        if node is None:
            continue
        vals = {}
        for s in node.inputs:
            if not hasattr(s, "default_value"):
                continue
            v = s.default_value
            vals[s.name] = [round(x, 5) for x in v] if hasattr(v, "__len__") else round(v, 5)
        if data.get(mat.name) != vals:
            changed[mat.name] = vals
        data[mat.name] = vals
    with open(PARAMS, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
    return changed


def tidy(nt):
    """Lay nodes out left to right by their depth from the output (readable in the Shader Editor)."""
    depth = {}

    def dep(n):                       # longest path to an output, memoised (graphs share nodes a lot)
        if n.name not in depth:
            depth[n.name] = 0
            users = [lk.to_node for s in n.outputs for lk in s.links]
            depth[n.name] = max((dep(u) + 1 for u in users), default=0)
        return depth[n.name]

    for n in nt.nodes:
        dep(n)
    rows = {}
    for n in nt.nodes:
        d = depth[n.name]
        r = rows.setdefault(d, 0)
        n.location = (-d * 260, -r * 220)
        rows[d] = r + 1
