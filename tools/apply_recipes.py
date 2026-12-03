#!/usr/bin/env python3
"""Apply the kit's recipes to a prepared export, turning its files into the port's.

    python3 -I tools/apply_recipes.py <recipes folder> <export>/ExportedProject

Each recipe names one file and the SHA-256 it must have before and after. A file that already has the
"after" hash is skipped, so the tool is safe to run again. A file with neither hash is reported and left
untouched: that export is not the one the recipes were made for (a different game version or AssetRipper
build, or a step before this one was skipped).

Recipes may copy text from other files of the export, so every result is worked out first, from the
files as exported, and only then written.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import UnsafePath, read_text, safe_path, sha256_text, tokenize, write_text  # noqa: E402

# Copies from another file of the export are only taken from code, as make_recipes.py makes them.
CODE_FILES = (".cs", ".shader")


class Export:
    def __init__(self, root):
        self.root = root
        self.cache = {}

    def tokens(self, rel):
        if rel not in self.cache:
            self.cache[rel] = tokenize(read_text(safe_path(self.root, rel)))[0]
        return self.cache[rel]


def apply_ops(rel, export, ops):
    tokens = export.tokens(rel)
    out = []
    pos = 0
    for op in ops:
        at = op["at"]
        if at < pos or at + op["del"] > len(tokens):
            raise ValueError("operation out of order or past the end of the file")
        out.extend(tokens[pos:at])
        for piece in op["ins"]:
            if isinstance(piece, str):
                out.append(piece)
                continue
            if len(piece) == 3:
                other, start, end = piece
                if not isinstance(other, str) or not other.endswith(CODE_FILES):
                    raise ValueError("copy from a file that isn't code: %r" % (other,))
                source = export.tokens(other)
            else:
                start, end = piece
                source = tokens
            if not 0 <= start < end <= len(source):
                raise ValueError("copy outside the file")
            out.extend(source[start:end])
        pos = at + op["del"]
    out.extend(tokens[pos:])
    return "".join(out)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    recipes, root = sys.argv[1:3]
    export = Export(root)
    results = {}
    already = failed = 0
    for folder, _, names in os.walk(recipes):
        for name in sorted(names):
            if not name.endswith(".json"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                recipe = json.load(f)
            rel = recipe["path"]
            path = safe_path(root, rel)
            if not os.path.isfile(path):
                print("missing: %s" % rel)
                failed += 1
                continue
            digest = sha256_text(read_text(path))
            if digest == recipe["result"]:
                already += 1
                continue
            if digest != recipe["base"]:
                print("not the expected file, left as it is: %s" % rel)
                failed += 1
                continue
            try:
                result = apply_ops(rel, export, recipe["ops"])
            except (ValueError, OSError) as error:
                result = None
                print("recipe could not be applied (%s): %s" % (error, rel))
            if result is None or sha256_text(result) != recipe["result"]:
                if result is not None:
                    print("recipe gave a different result, left as it is: %s" % rel)
                failed += 1
                continue
            results[path] = result
    for path, result in results.items():
        write_text(path + ".tmp", result)
        os.replace(path + ".tmp", path)
    print("Recipes applied: %d, already applied: %d, failed: %d" % (len(results), already, failed))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except UnsafePath as error:
        sys.exit("Stopped: %s. The kit's data may have been modified; get the kit again from its repository." % error)
