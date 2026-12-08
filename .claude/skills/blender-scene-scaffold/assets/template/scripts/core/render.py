"""World, camera and Cycles settings, and the look of the picture (scripts/render_params.json: colour
management, the compositor, the Cycles settings the user tunes)."""

import json
import os

import bpy
from mathutils import Vector

from core.env import PROJECT, log
from core.lighting import light_params
from core.objects import coll


# The user sets these in the GUI; harvest_render() writes them back. The exposure is part of the lighting
# (light_params.json). "compositor" is the scene's compositor node tree as data (render_tree / tree_data),
# None for none.
RENDER_PARAMS = os.path.join(PROJECT, "scripts", "render_params.json")
RENDER_DEFAULTS = {
    "view_transform": "AgX",
    "look": "None",
    "gamma": 1.0,
    "compositor": None,
    # Cycles (samples keep test renders quick; the final render sets its own with --samples)
    "cycles": {"samples": 64, "preview_samples": 1024, "use_adaptive_sampling": True,
               "use_preview_adaptive_sampling": True, "use_preview_denoising": False,
               "denoising_use_gpu": False},
    "persistent_data": False,  # (scn.render: keeps the scene between the frames of an animation)
}


def render_params():
    p = {k: dict(v) if isinstance(v, dict) and k != "compositor" else v for k, v in RENDER_DEFAULTS.items()}
    if os.path.exists(RENDER_PARAMS):
        for k, v in json.load(open(RENDER_PARAMS, encoding="utf-8")).items():
            if k == "cycles":
                p[k].update(v)
            else:
                p[k] = v
    return p


def _value(v):
    if isinstance(v, (int, float, str, bool)):
        return round(v, 6) if isinstance(v, float) else v
    return [round(c, 6) for c in v]


def _ramp_data(r):
    return {"color_mode": r.color_mode, "interpolation": r.interpolation, "hue_interpolation": r.hue_interpolation,
            "elements": [[round(e.position, 6), _value(e.color)] for e in r.elements]}


def _set_ramp(r, d):
    r.color_mode, r.interpolation, r.hue_interpolation = d["color_mode"], d["interpolation"], d["hue_interpolation"]
    while len(r.elements) > 1:
        r.elements.remove(r.elements[-1])
    r.elements[0].position, r.elements[0].color = d["elements"][0]
    for pos, color in d["elements"][1:]:
        r.elements.new(pos).color = color


CURVE_VALUES = ("black_level", "white_level", "clip_min_x", "clip_min_y", "clip_max_x", "clip_max_y", "use_clip",
                "extend", "tone")


def _curve_data(m):
    d = {k: _value(getattr(m, k)) for k in CURVE_VALUES if hasattr(m, k)}
    d["curves"] = [[[round(p.location[0], 6), round(p.location[1], 6), p.handle_type] for p in c.points]
                   for c in m.curves]
    return d


def _set_curve(m, d):
    for k in CURVE_VALUES:
        if k in d and hasattr(m, k):
            setattr(m, k, d[k])
    for c, pts in zip(m.curves, d["curves"]):
        while len(c.points) > len(pts):             # (a curve keeps at least two points)
            c.points.remove(c.points[-1])
        while len(c.points) < len(pts):
            c.points.new(0.5, 0.5)
        # the points stay sorted by x, so one written out of order would move: place them left to right, twice
        for _ in range(2):
            for p, (x, y, handle) in zip(c.points, pts):
                p.location = (x, y)
                p.handle_type = handle
    m.update()


_ID_TABLES = {"Image": "images", "Mask": "masks", "MovieClip": "movieclips", "Scene": "scenes", "Object": "objects",
              "VectorFont": "fonts", "Material": "materials", "Collection": "collections", "Text": "texts"}


def _id_data(v):
    """What it takes to find a datablock again; an image is loaded again from its file."""
    d = {"kind": v.bl_rna.identifier, "name": v.name}
    if isinstance(v, bpy.types.Image) and v.source == "FILE":
        # (absolute: "//" means nothing to a full build, which starts from an empty unsaved file)
        d["path"] = os.path.normpath(bpy.path.abspath(v.filepath, library=v.library))
        d["colorspace"] = v.colorspace_settings.name
    return d


def _find_id(d, where):
    if d["kind"] == "Image" and d.get("path"):
        try:
            img = bpy.data.images.load(d["path"], check_existing=True)
        except RuntimeError:
            log("WARNING: compositor:", where, "needs the image", d["path"], "which cannot be read")
            return None
        img.colorspace_settings.name = d["colorspace"]
        return img
    table = _ID_TABLES.get(d["kind"])
    found = getattr(bpy.data, table).get(d["name"]) if table else None
    if found is None:
        log("WARNING: compositor:", where, "needs", d["kind"], d["name"], "which the file does not have")
    return found


def tree_data(tree):
    """A compositor node tree as data: the group's sockets, each node's unlinked input values, its own properties
    and colour ramp or curves, the node groups it uses (nested), and the links (sockets by identifier)."""
    nodes = []
    for n in tree.nodes:
        d = {"name": n.name, "type": n.bl_idname, "location": _value(n.location), "label": n.label,
             "mute": n.mute, "width": round(n.width, 3), "hide": n.hide, "parent": n.parent.name if n.parent else None,
             "use_custom_color": n.use_custom_color, "color": _value(n.color),
             "inputs": {}, "outputs": {}, "ids": {}, "input_ids": {}, "props": {}, "ramps": {}, "curves": {}}
        for s in n.outputs:                             # (the RGB and Value nodes keep their value here)
            if hasattr(s, "default_value") and not isinstance(s.default_value, bpy.types.ID):
                d["outputs"][s.identifier] = _value(s.default_value)
        for s in n.inputs:
            if s.is_linked or not hasattr(s, "default_value"):
                continue
            v = s.default_value
            if isinstance(v, bpy.types.ID):             # (a font ...)
                d["input_ids"][s.identifier] = _id_data(v)
            elif v is not None:
                d["inputs"][s.identifier] = _value(v)
        for p in n.bl_rna.properties:
            if p.identifier in bpy.types.Node.bl_rna.properties:
                continue
            v = getattr(n, p.identifier)
            if isinstance(v, bpy.types.ColorRamp):
                d["ramps"][p.identifier] = _ramp_data(v)
            elif isinstance(v, bpy.types.CurveMapping):
                d["curves"][p.identifier] = _curve_data(v)
            elif p.is_readonly or (p.type == "ENUM" and v == ""):       # (a still image has no layers or views)
                continue
            elif isinstance(v, bpy.types.NodeTree):
                d["group"] = tree_data(v)
            elif isinstance(v, bpy.types.ID):
                d["ids"][p.identifier] = _id_data(v)
            elif isinstance(v, (int, float, str, bool)) or (p.type in ("FLOAT", "INT", "BOOLEAN") and p.is_array):
                d["props"][p.identifier] = _value(v)
        nodes.append(d)
    links = [[l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier, l.is_muted]
             for l in tree.links]
    sockets = [[i.name, i.in_out, i.socket_type, i.identifier] for i in tree.interface.items_tree
               if i.item_type == "SOCKET"]
    return {"name": tree.name, "sockets": sockets, "nodes": nodes, "links": links}


def _make_tree(data, groups):
    """A node tree from tree_data()'s data. groups: {name: (tree, identifiers)} of the node groups made so far
    (nodes that shared a group share it again). Returns (tree, {saved socket identifier: the new one}): a new
    interface numbers its sockets from the start, which differs once the user has removed one."""
    tree = bpy.data.node_groups.new(data["name"], "CompositorNodeTree")
    own = {}
    for name, in_out, kind, identifier in data["sockets"]:
        own[identifier] = tree.interface.new_socket(name, in_out=in_out, socket_type=kind).identifier
    ids = {}            # {node name: the identifiers that apply to its sockets}
    for d in data["nodes"]:
        n = tree.nodes.new(d["type"])
        n.name, n.label, n.mute, n.width, n.hide = d["name"], d["label"], d["mute"], d["width"], d["hide"]
        n.use_custom_color, n.color = d["use_custom_color"], d["color"]
        ids[n.name] = own if n.type in ("GROUP_INPUT", "GROUP_OUTPUT") else {}
        if "group" in d:
            g = d["group"]["name"]
            if g not in groups:
                groups[g] = _make_tree(d["group"], groups)
            n.node_tree, ids[n.name] = groups[g]
        for k, v in d["ids"].items():                   # (before the rest: a node's layer list follows its scene)
            setattr(n, k, _find_id(v, n.name))
        # (plain values first: an array's length can follow one, as in the Vector node's dimensions)
        for k, v in sorted(d["props"].items(), key=lambda kv: isinstance(kv[1], list)):
            try:
                setattr(n, k, v)
            except (AttributeError, TypeError, ValueError):
                log("WARNING: compositor: cannot set", d["name"], k)
        for k, v in d["ramps"].items():
            _set_ramp(getattr(n, k), v)
        for k, v in d["curves"].items():
            _set_curve(getattr(n, k), v)
        socks = {s.identifier: s for s in n.inputs}
        for k, v in d["inputs"].items():
            k = ids[n.name].get(k, k)
            if k not in socks:
                log("WARNING: compositor: no input", k, "on", d["name"])
                continue
            try:
                socks[k].default_value = v
            except (AttributeError, TypeError, ValueError):
                log("WARNING: compositor: cannot set", d["name"], k)
        for k, v in d["input_ids"].items():
            if k in socks:
                socks[k].default_value = _find_id(v, n.name)
        out_socks = {s.identifier: s for s in n.outputs}
        for k, v in d["outputs"].items():
            k = ids[n.name].get(k, k)
            if k in out_socks:
                try:
                    out_socks[k].default_value = v
                except (AttributeError, TypeError, ValueError):
                    log("WARNING: compositor: cannot set", d["name"], k)
    # (a child's location is its own number whatever the parent, so parents come first, locations last)
    for d in data["nodes"]:
        if d["parent"]:
            tree.nodes[d["name"]].parent = tree.nodes[d["parent"]]
    for d in data["nodes"]:
        tree.nodes[d["name"]].location = d["location"]
    for a, sa, b, sb, muted in data["links"]:
        sa, sb = ids[a].get(sa, sa), ids[b].get(sb, sb)
        out = next((s for s in tree.nodes[a].outputs if s.identifier == sa), None)
        inp = next((s for s in tree.nodes[b].inputs if s.identifier == sb), None)
        if out is None or inp is None:
            log("WARNING: compositor: cannot link", a, sa, "to", b, sb)
            continue
        tree.links.new(out, inp).is_muted = muted
    return tree, own


def render_tree(scn, data):
    """Make the scene's compositor from tree_data()'s data (None: no compositor)."""
    old = scn.compositing_node_group
    scn.compositing_node_group = None
    if old is not None and old.users == 0:
        bpy.data.node_groups.remove(old)
    if data:
        scn.compositing_node_group = _make_tree(data, {})[0]


def apply_look(scn):
    """Colour management (but the exposure), the Cycles settings and the compositor from render_params.json."""
    p = render_params()
    for k, v in p["cycles"].items():
        setattr(scn.cycles, k, v)
    scn.render.use_persistent_data = p["persistent_data"]
    vs = scn.view_settings
    vs.view_transform = p["view_transform"]
    vs.look = p["look"]
    vs.gamma = p["gamma"]
    render_tree(scn, p["compositor"])


def harvest_render():
    """Write the look as set in the GUI back to render_params.json: colour management (but the exposure,
    harvest_lights), the Cycles settings, the compositor."""
    scn = bpy.context.scene
    out = render_params()
    vs = scn.view_settings
    out.update(view_transform=vs.view_transform, look=vs.look, gamma=round(vs.gamma, 4))
    out["cycles"] = {k: getattr(scn.cycles, k) for k in RENDER_DEFAULTS["cycles"]}
    out["persistent_data"] = scn.render.use_persistent_data
    tree = scn.compositing_node_group
    out["compositor"] = tree_data(tree) if tree else None
    text = json.dumps(out, indent=1, ensure_ascii=False)     # (first: a failure must not leave the file cut short)
    with open(RENDER_PARAMS, "w", encoding="utf-8") as f:
        f.write(text)
    return out


def build_world_camera():
    """A dim world and a starting camera, to be replaced by the scene's own."""
    scn = bpy.context.scene
    world = bpy.data.worlds.new("World")
    scn.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.05, 0.05, 0.05, 1)
    cam_d = bpy.data.cameras.new("Camera")
    cam_d.lens = 35
    cam = bpy.data.objects.new("Camera", cam_d)
    cam.location = Vector((4.0, -4.0, 2.0))
    cam.rotation_euler = (Vector((0.0, 0.0, 0.8)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    coll("Cameras").objects.link(cam)
    scn.camera = cam


def setup_render(args):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.use_denoising = True
    scn.render.resolution_x = 1920
    scn.render.resolution_y = 1080
    scn.render.resolution_percentage = args.percent
    # (the exposure is part of the lighting: light_params.json, set by part "lights")
    scn.view_settings.exposure = light_params()["exposure"] if args.exposure is None else args.exposure
    apply_look(scn)
    if args.samples is not None:
        scn.cycles.samples = args.samples
    dev = None
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dt in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = dt
            except TypeError:
                continue
            prefs.refresh_devices()
            gpus = [d for d in prefs.devices if d.type == dt]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == dt
                dev = dt
                break
    except Exception as e:
        log("gpu setup failed:", e)
    scn.cycles.device = "GPU" if dev else "CPU"
    log("render device:", dev or "CPU")
