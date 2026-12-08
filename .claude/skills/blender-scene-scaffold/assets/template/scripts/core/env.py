"""The project's folder, the build log and small helpers every module uses."""

import math
import os


R = math.radians


PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))    # scripts/core/..


LOG = os.path.join(PROJECT, "renders", "build_log.txt")


def log(*a):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(" ".join(str(x) for x in a) + "\n")
