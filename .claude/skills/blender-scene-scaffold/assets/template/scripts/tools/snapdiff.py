"""Compare two snapshots of scripts/tools/snapshot.py; print every difference and exit 1 if there is any.

  python scripts/tools/snapdiff.py <before.json> <after.json> [--loose]

By default the order the vertices and faces were made in is not compared (some bmesh operators take sets,
whose order changes from run to run): the faces (corner coordinates in winding order, material, smooth) and
the set of points are. --loose also lets the faces and points change: counts, bounds of the evaluated mesh
and everything else must still match.
"""
import json
import sys

ORDER_KEYS = {"co", "loops", "mat_index", "smooth", "evaluated_co"}
LOOSE_KEYS = ORDER_KEYS | {"faces_canon", "points"}


def walk(a, b, path, out, loose):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k in (LOOSE_KEYS if loose else ORDER_KEYS):
                continue
            if k not in a:
                out.append("+ %s/%s" % (path, k))
            elif k not in b:
                out.append("- %s/%s" % (path, k))
            else:
                walk(a[k], b[k], "%s/%s" % (path, k), out, loose)
    elif a != b:
        sa, sb = json.dumps(a, ensure_ascii=False), json.dumps(b, ensure_ascii=False)
        out.append("~ %s: %s -> %s" % (path, sa[:200], sb[:200]))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    loose = "--loose" in sys.argv
    a, b = (json.load(open(p, encoding="utf-8")) for p in args[:2])
    a.pop("file", None)
    b.pop("file", None)
    out = []
    walk(a, b, "", out, loose)
    print("totals before:", a["totals"])
    print("totals after: ", b["totals"])
    for line in out[:400]:
        print(line)
    if len(out) > 400:
        print("... %d more" % (len(out) - 400))
    print("differences:", len(out))
    sys.exit(1 if out else 0)


if __name__ == "__main__":
    main()
