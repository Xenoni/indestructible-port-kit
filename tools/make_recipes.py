#!/usr/bin/env python3
"""Maintainer tool: write the recipes that turn a prepared export into the port.

    python3 -I tools/make_recipes.py <prepared export> <port project> <recipes folder>

<prepared export> is an AssetRipper export after the kit's earlier steps (GUIDs, meshes, textures,
lightmaps, renames); <port project> is the finished port. For every text file that differs, a recipe
(<recipes folder>/<path>.json) records the edit as token operations:

    {"path": ..., "base": sha256 of the prepared file, "result": sha256 of the port's file,
     "ops": [{"at": token, "del": count, "ins": [piece, ...]}, ...]}

A piece is one of:
    "text"                 text written for the port
    [start, end]           copy these tokens of the same file, as exported
    [path, start, end]     copy these tokens of another file of the export (code files only)

Any run of 4 or more tokens found in the same file, or of 6 or more found in another code file of the
same type, is written as a copy, never as text: recipes carry what the port changed, not the game's own
code. check_recipes.py verifies it. Files that a kit step makes in Unity (data/particle_prefabs.txt)
get no recipe.
"""
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import for_kit, read_text, sha256_text, split_lines, tokenize, tokenize_line  # noqa: E402

TEXT_EXTENSIONS = {".cs", ".shader", ".cginc", ".txt", ".xml", ".json", ".prefab", ".unity", ".mat",
                   ".asset", ".anim", ".controller", ".physicMaterial", ".meta"}
CODE_EXTENSIONS = {".cs", ".shader", ".cginc"}
MIN_COPY = 4
MIN_OTHER_FILE_COPY = 6
# normalize_guids.py gives every .meta this timeCreated; the port's own values don't matter to Unity.
TIME_CREATED = re.compile(r"^timeCreated: \d+$", re.M)
FIXED_TIME = "timeCreated: 0"
KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class Source:
    """The tokens of one or more files, and where each run of MIN_COPY tokens starts."""

    def __init__(self):
        self.tokens = {}
        self.index = {}

    def add(self, rel, tokens):
        self.tokens[rel] = tokens
        for i in range(len(tokens) - MIN_COPY + 1):
            self.index.setdefault(tuple(tokens[i:i + MIN_COPY]), []).append((rel, i))

    def longest(self, new_tokens, i):
        """Longest run of the source matching new_tokens from i: (file, start, length)."""
        best = (None, -1, 0)
        for rel, start in self.index.get(tuple(new_tokens[i:i + MIN_COPY]), ()):
            old = self.tokens[rel]
            length = MIN_COPY
            while (i + length < len(new_tokens) and start + length < len(old)
                   and new_tokens[i + length] == old[start + length]):
                length += 1
            if length > best[2]:
                best = (rel, start, length)
        return best


def code_sources(prepared, ext):
    source = Source()
    for folder, _, names in os.walk(os.path.join(prepared, "Assets")):
        for name in sorted(names):
            if os.path.splitext(name)[1] == ext:
                path = os.path.join(folder, name)
                source.add(os.path.relpath(path, prepared), tokenize(read_text(path))[0])
    return source


def encode_insert(new_tokens, own, others):
    """Inserted tokens as text pieces and copies of the export's files."""
    pieces = []
    literal = []
    i = 0
    while i < len(new_tokens):
        _, start, length = own.longest(new_tokens, i)
        piece = [start, start + length] if length >= MIN_COPY else None
        if others is not None:
            rel, other_start, other_length = others.longest(new_tokens, i)
            if other_length >= MIN_OTHER_FILE_COPY and other_length > length:
                piece, length = [rel, other_start, other_start + other_length], other_length
        if piece:
            if literal:
                pieces.append("".join(literal))
                literal = []
            pieces.append(piece)
            i += length
        else:
            literal.append(new_tokens[i])
            i += 1
    if literal:
        pieces.append("".join(literal))
    return pieces


def make_recipe(rel, old_text, new_text, others):
    old_lines, new_lines = split_lines(old_text), split_lines(new_text)
    old_tokens, line_starts = tokenize(old_text)
    own = Source()
    own.add(rel, old_tokens)
    ops = []
    lines = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in lines.get_opcodes():
        if tag == "equal":
            continue
        base = line_starts[i1]
        old_block = [t for line in old_lines[i1:i2] for t in tokenize_line(line)]
        new_block = [t for line in new_lines[j1:j2] for t in tokenize_line(line)]
        words = difflib.SequenceMatcher(None, old_block, new_block, autojunk=False)
        for wtag, a1, a2, b1, b2 in words.get_opcodes():
            if wtag == "equal":
                continue
            ops.append({"at": base + a1, "del": a2 - a1,
                        "ins": encode_insert(new_block[b1:b2], own, others) if b2 > b1 else []})
    return {"path": rel, "base": sha256_text(old_text), "result": sha256_text(new_text), "ops": ops}


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    prepared, port, out = sys.argv[1:4]
    with open(os.path.join(KIT, "data", "particle_prefabs.txt")) as f:
        skip = {line.strip() for line in f if line.strip()}
    sources = {}
    written = 0
    walked = [(folder, names) for top in ("Assets", "ProjectSettings", "Packages")
              for folder, _, names in os.walk(os.path.join(port, top))]
    for folder, names in walked:
        for name in sorted(names):
            ext = os.path.splitext(name)[1]
            if ext not in TEXT_EXTENSIONS:
                continue
            target = os.path.join(folder, name)
            rel = os.path.relpath(target, port)
            source = os.path.join(prepared, rel)
            if rel in skip or not os.path.exists(source):
                continue
            old_text, new_text = read_text(source), for_kit(read_text(target))
            if ext == ".meta":
                new_text = TIME_CREATED.sub(FIXED_TIME, new_text)
            if old_text == new_text:
                continue
            others = None
            if ext in CODE_EXTENSIONS:
                if ext not in sources:
                    sources[ext] = code_sources(prepared, ext)
                others = sources[ext]
            recipe = make_recipe(rel, old_text, new_text, others)
            path = os.path.join(out, rel + ".json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                json.dump(recipe, f, indent=1, ensure_ascii=False)
            written += 1
    print("recipes written: %d" % written)


if __name__ == "__main__":
    main()
