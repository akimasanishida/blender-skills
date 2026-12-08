"""Differences between two measurements of measure.py, as a table per top-level collection (plain Python).

    python report.py <prev.json> <cur.json> [--all] [--quiet-if-same]

prev may be missing (first measurement: everything is new). --all prints every collection, not only the
changed ones. --quiet-if-same prints nothing when nothing changed (for the Stop hook).
"""
import json
import os
import sys
import unicodedata

DEFECTS = ["boundary", "nonmanifold", "flipped", "inverted", "no_material"]
COLUMNS = [("verts", "頂点数"), ("boundary", "開いた辺"), ("nonmanifold", "非多様体"), ("flipped", "向きの食い違い"),
           ("inverted", "裏返り"), ("no_material", "空のスロットの面"), ("unassigned", "材質未割り当て")]
MAX_OBJECTS = 12


def _w(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def _pad(s, n, right=False):
    sp = " " * max(0, n - _w(s))
    return sp + s if right else s + sp


def _cell(key, a, b):
    if a == b:
        return "{:,}".format(b)
    s = "{:,} ({:+,})".format(b, b - a)
    return s + " !" if key in DEFECTS and b > a else s


def _sums(m):
    out = {}
    for name, d in (m or {}).get("objects", {}).items():
        c = out.setdefault(d["collection"], {k: 0 for k, _ in COLUMNS} | {"base_verts": 0})
        for k in c:
            c[k] += d.get(k, 0)                 # (a key added since the older measurement: 0)
    return out


def report(prev, cur, show_all=False):
    """Returns (text, changed)."""
    ps, cs = _sums(prev), _sums(cur)
    zero = {k: 0 for k, _ in COLUMNS} | {"base_verts": 0}
    rows, same, diff = [], 0, False
    for coll in sorted(set(ps) | set(cs)):
        a, b = ps.get(coll, zero), cs.get(coll, zero)
        diff |= a != b or (coll in ps) != (coll in cs)
        if a == b and coll in ps and coll in cs and not show_all:
            same += 1
            continue
        cells = [_cell(k, a[k], b[k]) for k, _ in COLUMNS]
        if b["verts"] != a["verts"] and b["base_verts"] != a["base_verts"]:
            cells[0] += " 元 {:,} ({:+,})".format(b["base_verts"], b["base_verts"] - a["base_verts"])
        rows.append(([coll + ("（新規）" if coll not in ps else "（削除）" if coll not in cs else "")] + cells))

    po, co = (prev or {}).get("objects", {}), cur.get("objects", {})
    worse = []
    for name, d in co.items():
        p = po.get(name, {})
        up = ["%s %d→%d" % (lab, p.get(k, 0), d.get(k, 0)) for k, lab in COLUMNS if k in DEFECTS
              and d.get(k, 0) > p.get(k, 0)]
        if up:
            worse.append("  %s [%s]: %s" % (name, d["collection"], ", ".join(up)))

    pm, cm = (prev or {}).get("materials", {}), cur.get("materials", {})
    mat_lines = ["  + %s（ノード %d）" % (n, cm[n]["nodes"]) for n in sorted(set(cm) - set(pm))]
    mat_lines += ["  - %s" % n for n in sorted(set(pm) - set(cm))]
    mat_lines += ["  ~ %s ノード %d → %d" % (n, pm[n]["nodes"], cm[n]["nodes"])
                  for n in sorted(set(pm) & set(cm)) if pm[n]["nodes"] != cm[n]["nodes"]]
    pi, ci = set((prev or {}).get("missing_images", [])), set(cur.get("missing_images", []))
    img_lines = ["  + %s !" % s for s in sorted(ci - pi)] + ["  - %s（解消）" % s for s in sorted(pi - ci)]

    changed = diff or bool(worse or mat_lines or img_lines)
    head = ["コレクション"] + [lab for _, lab in COLUMNS]
    out = ["測定  %s（前回 %s）  %s 秒" % (cur.get("time", "?"), (prev or {}).get("time", "なし"),
                                         cur.get("seconds", "?"))]
    if rows:
        tot = [_cell(k, sum(x[k] for x in ps.values()), sum(x[k] for x in cs.values())) for k, _ in COLUMNS]
        table = [head] + rows + [["合計"] + tot]
        widths = [max(_w(r[i]) for r in table) for i in range(len(head))]
        for r in table:
            out.append("  ".join(_pad(c, widths[i], right=i > 0) for i, c in enumerate(r)))
    if same:
        out.append("変化なし: %d コレクション（省略）" % same)
    if worse:
        out.append("欠陥が増えたオブジェクト:")
        out += worse[:MAX_OBJECTS] + (["  ...ほか %d" % (len(worse) - MAX_OBJECTS)] if len(worse) > MAX_OBJECTS else [])
    if mat_lines:
        out.append("材質:")
        out += mat_lines[:MAX_OBJECTS] + (["  ...ほか %d" % (len(mat_lines) - MAX_OBJECTS)]
                                          if len(mat_lines) > MAX_OBJECTS else [])
    if img_lines:
        out.append("画像の欠落:")
        out += img_lines
    if not changed:
        out.append("変化なし")
    return "\n".join(out), changed


def load(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    prev, cur = load(args[0]), load(args[1])
    text, changed = report(prev, cur, "--all" in sys.argv)
    if changed or "--quiet-if-same" not in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()
