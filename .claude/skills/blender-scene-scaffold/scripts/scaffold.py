"""Set up a new project that builds a Blender scene from scripts.

    python scaffold.py --target <folder> --scene <name>

Copies the template (assets/template) into <folder>, with sim_place.py from the sim-placement skill, and fills in
the scene's name. Also copies the general harness (.claude/ without what belongs to one project, .mcp.json) when
<folder> does not have .claude/skills yet. Standard library only.

Nothing is overwritten: if any file it would write already exists, it lists them, writes nothing and exits with 2.
A folder too deep for Blender's Python (see MAX_PATH) is refused the same way, with exit code 3.
"""
import argparse
import os
import re
import shutil
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(SKILL, "assets", "template")
SKILLS = os.path.dirname(SKILL)
HARNESS = os.path.dirname(SKILLS)           # the .claude folder this skill is in
SIM_PLACE = os.path.join(SKILLS, "sim-placement", "scripts", "sim_place.py")

# template path -> project path (the template keeps them apart so that its rules are not read as this project's)
MAPPING = {"scripts": "scripts", "docs": "docs", "CLAUDE.md": "CLAUDE.md", "gitignore": ".gitignore",
           "rules/project": ".claude/rules/project", "metrics.json": ".claude/metrics.json"}

# .claude/ items that belong to one project or one machine (folders skipped by name anywhere; files and the
# folders in HARNESS_SKIP_PATHS by their path in .claude/, so that the skill's template keeps its own metrics.json)
HARNESS_SKIP = {"state", "__pycache__", "evals", "harness-setup"}
HARNESS_SKIP_PATHS = {os.path.join("rules", "project"), "metrics.json", "settings.local.json"}

TEXT = {".py", ".ps1", ".md", ".json", ""}

# Blender's Python on Windows fails on paths of 260 characters or more, whatever the system's long path setting
MAX_PATH = 260
# room for what the project adds later (longer part and family names, bake/ and renders/ files)
ROOM = 30
PYC = "__pycache__/%s.cpython-399.pyc"      # what importing a .py writes beside it (the version's length is typical)


def template_files():
    """[(source, path relative to the project)]"""
    out = []
    for src, dst in MAPPING.items():
        path = os.path.join(TEMPLATE, *src.split("/"))
        if os.path.isfile(path):
            out.append((path, dst.replace("/", os.sep)))
            continue
        for folder, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                full = os.path.join(folder, f)
                out.append((full, os.path.join(dst.replace("/", os.sep), os.path.relpath(full, path))))
    out.append((SIM_PLACE, os.path.join("scripts", "sim_place.py")))
    return out


def harness_files():
    out = []
    mcp = os.path.join(os.path.dirname(HARNESS), ".mcp.json")
    if os.path.exists(mcp):
        out.append((mcp, ".mcp.json"))
    for folder, dirs, files in os.walk(HARNESS):
        rel = os.path.relpath(folder, HARNESS)
        dirs[:] = [d for d in dirs if d not in HARNESS_SKIP
                   and os.path.normpath(os.path.join(rel, d)) not in HARNESS_SKIP_PATHS]
        for f in files:
            if os.path.normpath(os.path.join(rel, f)) not in HARNESS_SKIP_PATHS:
                out.append((os.path.join(folder, f), os.path.normpath(os.path.join(".claude", rel, f))))
    return out


def stale_state(target):
    """Measurements left in the project's state folder (a new project has none)."""
    state = os.path.join(target, ".claude", "state")
    if not os.path.isdir(state):
        return []
    return sorted(os.path.join(".claude", "state", f) for f in os.listdir(state) if f.startswith("metrics"))


def enable_mcp(target):
    """Turn on the Blender server of .mcp.json for this machine, so that the first session has it."""
    path = os.path.join(target, ".claude", "settings.local.json")
    if os.path.exists(os.path.join(target, ".mcp.json")) and not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write('{\n  "enabledMcpjsonServers": [\n    "blender"\n  ]\n}\n')


def longest_path(target, files):
    """The longest path the project's files come to, with the compiled files Blender writes for its imports."""
    def full(rel):
        path = os.path.join(target, rel)
        # (skills' own scripts are not imported by the build)
        if rel.endswith(".py") and not rel.startswith(os.path.join(".claude", "skills")):
            folder, name = os.path.split(path)
            return os.path.join(folder, PYC % os.path.splitext(name)[0])
        return path
    return max((full(rel) for _, rel in files), key=len)


def write(src, dst, scene, fill):
    """fill: the file is one of the template's for the new project (the harness's copy of this skill, template
    included, is copied as it is, so that the copy can make further projects)."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if fill and os.path.splitext(src)[1] in TEXT:
        with open(src, encoding="utf-8", newline="") as f:
            text = f.read()
        with open(dst, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace("{{SCENE}}", scene))
    else:
        shutil.copyfile(src, dst)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="the new project's folder (made if missing)")
    ap.add_argument("--scene", required=True, help="the .blend's name: lower case letters, digits, underscores")
    args = ap.parse_args()

    if not re.fullmatch(r"[a-z][a-z0-9_]*", args.scene):
        sys.exit("--scene must be lower case letters, digits and underscores, starting with a letter: %r" % args.scene)
    if not os.path.exists(SIM_PLACE):
        sys.exit("sim_place.py not found: %s\nThe sim-placement skill must stand beside this skill." % SIM_PLACE)

    target = os.path.abspath(args.target)
    files = template_files()
    to_fill = set(rel for _, rel in files)
    if not os.path.isdir(os.path.join(target, ".claude", "skills")):
        files += harness_files()
    else:
        # .claude/ was put there by hand: it comes without what sits beside it
        mcp = os.path.join(os.path.dirname(HARNESS), ".mcp.json")
        if os.path.exists(mcp) and not os.path.exists(os.path.join(target, ".mcp.json")):
            files.append((mcp, ".mcp.json"))
    clash = sorted(rel for _, rel in files if os.path.exists(os.path.join(target, rel)))
    # another project's measurements would show up as this scene's first differences
    clash += stale_state(target)
    if clash:
        print("Nothing written: these already exist in %s:" % target, file=sys.stderr)
        for rel in clash:
            print("  " + rel, file=sys.stderr)
        print("If .claude/ was copied from another project, start from an empty folder instead.", file=sys.stderr)
        sys.exit(2)
    longest = longest_path(target, files)
    if len(longest) + ROOM >= MAX_PATH:
        print("Nothing written: the folder is too deep for Blender's Python, whose paths must stay under %d characters."
              % MAX_PATH, file=sys.stderr)
        print("  longest path: %d characters (%s)" % (len(longest), longest), file=sys.stderr)
        print("  use a folder of at most %d characters; this one has %d"
              % (MAX_PATH - ROOM - 1 - (len(longest) - len(target)), len(target)), file=sys.stderr)
        sys.exit(3)

    for src, rel in files:
        write(src, os.path.join(target, rel), args.scene, rel in to_fill)
    enable_mcp(target)
    print("Wrote %d files to %s" % (len(files), target))
    print("Next: open a Claude Code session in that folder and run ./scripts/run.ps1 (expect DONE and %s.blend)."
          % args.scene)


if __name__ == "__main__":
    main()
