"""Procedural materials, one module per family (see graph.py for the contract)."""

import importlib

from . import graph

FAMILIES = []     # the family modules of this package, e.g. ["wood", "metal"]


ERRORS = {}      # family or material -> traceback of the last build (a broken draft does not stop the rest)


def _modules(families=None):
    import traceback
    mods = []
    for fam in families or FAMILIES:
        try:
            m = importlib.import_module("." + fam, __name__)
            mods.append(importlib.reload(m))
        except ModuleNotFoundError as e:
            if e.name and e.name.endswith("." + fam):
                continue                      # family not written yet
            ERRORS[fam] = traceback.format_exc()
        except Exception:
            ERRORS[fam] = traceback.format_exc()
    return mods


def build(families=None, only=None):
    """Build the node groups and materials of the families; returns {material name: material}.

    only: material names to (re)build (their groups are rebuilt too). The confirmed values in
    mat_params.json win over the defaults in the code.
    """
    import traceback
    importlib.reload(graph)
    ERRORS.clear()
    confirmed = graph.load_params()
    made = {}
    for mod in _modules(families):
        want = {k: v for k, v in mod.MATERIALS.items() if not only or k in only}
        groups = {grp for grp, _ in want.values()}
        broken = set()
        for gname, (inputs, fn) in mod.GROUPS.items():
            if gname in groups:
                try:
                    graph.build_group(gname, inputs, fn)
                except Exception:
                    ERRORS[gname] = traceback.format_exc()
                    broken.add(gname)
        for mname, (gname, values) in want.items():
            if gname in broken:
                continue
            try:
                made[mname] = graph.build_material(mname, gname, values, confirmed.get(mname))
            except Exception:
                ERRORS[mname] = traceback.format_exc()
    return made
