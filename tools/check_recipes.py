#!/usr/bin/env python3
"""Maintainer tool: check that the recipes carry no text of the original game before publishing them.

    python3 -I tools/check_recipes.py <recipes folder> <prepared export>

Every line of text written in a recipe (not copied) is compared with every line of the export's text
files of the same types. A written line of 30 or more characters that also appears in the export is
reported: it should have been a copy, or the edit should be done by a script instead. Also prints how much text the recipes
write, per file type and for the largest files.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import read_text  # noqa: E402

MIN_LINE = 30


def export_lines(root, extensions):
    lines = set()
    for folder, _, names in os.walk(os.path.join(root, "Assets")):
        for name in names:
            if os.path.splitext(name)[1] in extensions:
                for line in read_text(os.path.join(folder, name)).splitlines():
                    line = line.strip()
                    if len(line) >= MIN_LINE:
                        lines.add(line)
    return lines


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    recipes_dir, prepared = sys.argv[1:3]
    recipes = []
    for folder, _, names in os.walk(recipes_dir):
        for name in names:
            if name.endswith(".json"):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    recipes.append(json.load(f))
    extensions = {os.path.splitext(r["path"])[1] for r in recipes}
    known = export_lines(prepared, extensions)
    by_type = collections.Counter()
    by_file = collections.Counter()
    leaks = []
    for recipe in recipes:
        for op in recipe["ops"]:
            for piece in op["ins"]:
                if not isinstance(piece, str):
                    continue
                by_type[os.path.splitext(recipe["path"])[1]] += len(piece)
                by_file[recipe["path"]] += len(piece)
                for line in piece.splitlines():
                    if len(line.strip()) >= MIN_LINE and line.strip() in known:
                        leaks.append((recipe["path"], line.strip()))
    print("recipes: %d, written text: %d chars" % (len(recipes), sum(by_type.values())))
    for ext, size in by_type.most_common():
        print("  %-10s %8d" % (ext, size))
    print("largest:")
    for path, size in by_file.most_common(10):
        print("  %8d  %s" % (size, path))
    print("lines also found in the export: %d" % len(leaks))
    for path, line in leaks[:50]:
        print("  %s: %s" % (path, line[:100]))
    if leaks:
        sys.exit(1)


if __name__ == "__main__":
    main()
