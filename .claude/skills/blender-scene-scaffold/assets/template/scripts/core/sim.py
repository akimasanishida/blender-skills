"""The simulation results kept in bake/, for sim_place.settle() and sim_place.drape().

    import sim_place
    from core.sim import cache
    sim_place.settle(active, passive, cache=cache())
"""

import os

import sim_place

from core.env import PROJECT


CACHE_FILE = os.path.join(PROJECT, "bake", "sim_place.json")


REBAKE = False          # --rebake: run the simulations again


NO_SIM = False          # --no-sim: stop instead of running a simulation the cache does not have


_cache = None


def cache():
    global _cache
    if _cache is None:
        _cache = sim_place.Cache(CACHE_FILE, rebake=REBAKE, no_sim=NO_SIM)
    return _cache


def prune():
    """After a full build: drop results no longer asked for."""
    if os.path.exists(CACHE_FILE):
        cache().prune()
