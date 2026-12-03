#!/usr/bin/env python3
"""Maintainer tool: check that the kit carries no text of the original game before publishing it.

    python3 -I tools/check_recipes.py <recipes folder> <prepared export> [--json report.json]

Run it locally, on your own prepared export (every step of the pipeline up to move_files.py, docs/ARCHITECTURE.md). The export
never leaves your computer and must never be uploaded anywhere, CI included.

What the kit writes is compared with every text file of the export (code, shaders, scenes, prefabs,
settings, localization, configuration), whatever its type or folder:

- the text each recipe writes (not what it copies from your files);
- the port's own files (files/), the kit's data (data/) and every other text file of the kit (docs, tools,
  iOS template), found next to the recipes folder.

Checks, each tuned on the real kit and export (see docs/audits/LEGAL_AUDIT.md):

1. lines: a line of 30 or more characters, written by a recipe or in a prose file (docs, localization), that
   is also a line of the export. Own code isn't compared line by line: lines such as
   "for (int i = 0; i < count; i++)" are in every C# program; the run check covers it;
2. runs: a run of tokens that also occurs in the export, ignoring spaces, line breaks, indentation and
   letter case (30 tokens for code and data, 8 for prose such as localization, XML and Markdown). C#
   "using" lines are left out, since every file has them, and so are runs in prose that are only a file
   path (docs name the game's files);
3. renamed copies: a run of 80 tokens whose shape matches the export once identifiers and numbers are
   masked (a copy with renamed variables). Lists of literals are left out: their shape is always the same;
4. spread: one game file whose text the recipes reproduce in many short pieces (60 or more tokens, counted
   with 6-token pieces), which would stay under the run limit if a passage were cut up.

Files that Unity generates (files/ProjectSettings, files/Packages, .meta files) match the export's own
Unity-generated files by nature; their matches are listed for review but don't fail the check.

No automated check proves that the kit is free of the game's text or of anything else it must not
carry. It catches mistakes in the maintainer tools and obvious copies; a human still reviews what goes in.
"""
import argparse
import collections
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import TOKEN, read_text  # noqa: E402

MIN_LINE = 30
MIN_RUN_CODE = 30
MIN_RUN_PROSE = 8
SHAPE_RUN = 80
SPREAD_PIECE = 6
SPREAD_LIMIT = 60

PROSE = {".txt", ".xml", ".md", ".po", ".html", ".csv", ".strings"}
# Every text type an export can hold (and the kit's own types).
TEXT = PROSE | {".cs", ".shader", ".cginc", ".hlsl", ".glsl", ".compute", ".prefab", ".unity", ".asset", ".mat",
                ".anim", ".controller", ".overrideController", ".physicMaterial", ".physicsMaterial2D", ".mask",
                ".guiskin", ".fontsettings", ".flare", ".renderTexture", ".cubemap", ".lighting", ".json",
                ".yml", ".yaml", ".plist", ".xcprivacy", ".py", ".sh", ".toml", ".meta", ".inputactions"}
USING = re.compile(r"^\s*using\s+[A-Za-z0-9_.=\s]+;\s*$", re.M)
CS_KEYWORDS = frozenset("""abstract as base bool break byte case catch char checked class const continue decimal
default delegate do double else enum event explicit extern false finally fixed float for foreach goto if implicit
in int interface internal is lock long namespace new null object operator out override params private protected
public readonly ref return sbyte sealed short sizeof stackalloc static string struct switch this throw true try
typeof uint ulong unchecked unsafe ushort using virtual void volatile while var get set yield""".split())


def is_unity_generated(where):
    return where.startswith(("files/ProjectSettings/", "files/Packages/")) or where.endswith(".meta")


def tokens(text, ext=""):
    """Tokens without whitespace; for C#, without "using" lines."""
    if ext == ".cs":
        text = USING.sub("", text)
    return [t.lower() for t in TOKEN.findall(text) if not t.isspace()]


def shape(toks):
    out = []
    for t in toks:
        if t[0].isdigit():
            out.append("N")
        elif t[0].isalpha() or t[0] == "_":
            out.append(t if t in CS_KEYWORDS else "I")
        else:
            out.append(t)
    return out


PATH_TOKEN = re.compile(r"^[a-z0-9_]+$|^[./\\-]$")


def is_path(toks):
    """A run that is only a file path ("assets / scenes / x . unity"): a fact docs may name."""
    return toks.count("/") >= 2 and all(PATH_TOKEN.match(t) for t in toks)


def literal_list(shaped):
    """A list of literals ("a", "b", ... or 1, 2, ...): its shape matches every other such list."""
    return sum(1 for t in shaped if t in ('"', ",", "I", "N", "'")) >= 0.9 * len(shaped)


def shingles(seq, k):
    return [hash(tuple(seq[i:i + k])) for i in range(len(seq) - k + 1)]


class Piece:
    """Text the kit writes: one recipe piece, or one kit file."""

    def __init__(self, where, text, ext, from_recipe):
        self.where = where
        self.ext = ext
        self.text = text
        self.from_recipe = from_recipe
        self.toks = tokens(text, ext)
        self.min_run = MIN_RUN_PROSE if ext in PROSE else MIN_RUN_CODE
        self.shaped = shape(self.toks) if ext in (".cs", ".shader", ".cginc", ".py") else None


def kit_pieces(recipes_dir):
    """Every piece of text the kit writes or holds, from the kit the recipes folder belongs to."""
    pieces = []
    for folder, _, names in os.walk(recipes_dir):
        for name in sorted(names):
            if not name.endswith(".json"):
                continue
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                recipe = json.load(f)
            ext = os.path.splitext(recipe["path"])[1]
            for i, op in enumerate(recipe["ops"]):
                for j, piece in enumerate(op["ins"]):
                    if isinstance(piece, str):
                        pieces.append(Piece("recipes/%s (op %d, piece %d)" % (recipe["path"], i, j), piece, ext, True))
    kit = os.path.dirname(os.path.abspath(recipes_dir))
    for rel in kit_files(kit):
        if rel.startswith("recipes/"):
            continue
        ext = os.path.splitext(rel)[1]
        name = os.path.basename(rel)
        if ext in TEXT or name in ("LICENSE", "CODEOWNERS", "pre-commit", ".gitignore"):
            text = read_text(os.path.join(kit, rel))
            pieces.append(Piece(rel, text, ext, False))
    return pieces


def kit_files(kit):
    """The kit's files: what git tracks, or every file outside a git checkout."""
    try:
        out = subprocess.run(["git", "-C", kit, "ls-files", "-z"], check=True, capture_output=True).stdout
        return [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        found = []
        for folder, dirs, names in os.walk(kit):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            found.extend(os.path.relpath(os.path.join(folder, n), kit).replace(os.sep, "/") for n in names)
        return found


def game_files(export):
    for base in ("Assets", "ProjectSettings", "Packages"):
        for folder, _, names in os.walk(os.path.join(export, base)):
            for name in sorted(names):
                ext = os.path.splitext(name)[1]
                if ext in TEXT:
                    path = os.path.join(folder, name)
                    yield os.path.relpath(path, export).replace(os.sep, "/"), ext, read_text(path)


def scan(pieces, game):
    """pieces: [Piece]; game: iterable of (rel, ext, text). Returns findings: dicts with kind, where, size,
    sample and source (a game file)."""
    k = MIN_RUN_PROSE
    run_want = set()
    shape_want = set()
    spread_index = collections.defaultdict(list)
    line_want = {}
    for n, p in enumerate(pieces):
        run_want.update(shingles(p.toks, k))
        if p.shaped is not None:
            shape_want.update(shingles(p.shaped, SHAPE_RUN))
        if p.from_recipe:
            for i, h in enumerate(shingles(p.toks, SPREAD_PIECE)):
                spread_index[h].append((n, i))
        if p.from_recipe or p.ext in PROSE:
            for line in p.text.splitlines():
                line = line.strip()
                if len(line) >= MIN_LINE:
                    line_want.setdefault(line, n)
    run_found = {}
    shape_found = {}
    line_found = {}
    spread = collections.defaultdict(set)
    for rel, ext, text in game:
        for line in text.splitlines():
            line = line.strip()
            if line in line_want and line not in line_found:
                line_found[line] = rel
        toks = tokens(text, ext)
        for h in shingles(toks, k):
            if h in run_want and h not in run_found:
                run_found[h] = rel
        if shape_want and ext in (".cs", ".shader", ".cginc"):
            for h in shingles(shape(toks), SHAPE_RUN):
                if h in shape_want and h not in shape_found:
                    shape_found[h] = rel
        for h in set(shingles(toks, SPREAD_PIECE)):
            for n, i in spread_index.get(h, ()):
                spread[rel].update((n, i + d) for d in range(SPREAD_PIECE))

    findings = []

    def add(kind, piece, size, sample, source):
        findings.append({"kind": kind, "where": piece.where, "size": size, "sample": sample[:120],
                         "source": source, "unity_generated": is_unity_generated(piece.where)})

    for p in pieces:
        for line in p.text.splitlines() if (p.from_recipe or p.ext in PROSE) else ():
            line = line.strip()
            if line in line_found:
                add("line", p, len(line), line, line_found[line])
        hs = shingles(p.toks, k)
        i = 0
        while i < len(hs):
            if hs[i] in run_found:
                j = i
                while j < len(hs) and hs[j] in run_found:
                    j += 1
                length = j - i + k - 1
                run = p.toks[i:j + k - 1]
                if length >= p.min_run and not (p.ext in PROSE and is_path(run)):
                    add("run", p, length, " ".join(p.toks[i:j + k - 1]), run_found[hs[i]])
                i = j
            else:
                i += 1
        if p.shaped is not None:
            hs = shingles(p.shaped, SHAPE_RUN)
            i = 0
            while i < len(hs):
                if hs[i] in shape_found and not literal_list(p.shaped[i:i + SHAPE_RUN]):
                    j = i
                    while j < len(hs) and hs[j] in shape_found:
                        j += 1
                    add("renamed", p, j - i + SHAPE_RUN - 1, " ".join(p.toks[i:j + SHAPE_RUN - 1]), shape_found[hs[i]])
                    i = j
                else:
                    i += 1
    for rel, covered in spread.items():
        if len(covered) >= SPREAD_LIMIT:
            where = collections.Counter(pieces[n].where.split(" (")[0] for n, _ in covered).most_common(1)[0][0]
            findings.append({"kind": "spread", "where": where, "size": len(covered),
                             "sample": "%d written tokens of the recipes, in 6-token pieces" % len(covered),
                             "source": rel, "unity_generated": False})
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recipes")
    parser.add_argument("export", help="prepared export (the folder with Assets/)")
    parser.add_argument("--json", help="also write the findings to this file")
    args = parser.parse_args()
    if not os.path.isdir(os.path.join(args.export, "Assets")):
        sys.exit("%s has no Assets folder; give the prepared export's ExportedProject." % args.export)
    pieces = kit_pieces(args.recipes)
    findings = scan(pieces, game_files(args.export))

    by_type = collections.Counter()
    by_file = collections.Counter()
    for p in pieces:
        if p.from_recipe:
            path = p.where.split(" (")[0]
            by_type[os.path.splitext(path)[1]] += len(p.text)
            by_file[path] += len(p.text)
    print("recipes: written text: %d chars" % sum(by_type.values()))
    for ext, size in by_type.most_common():
        print("  %-10s %8d" % (ext, size))
    print("largest:")
    for path, size in by_file.most_common(10):
        print("  %8d  %s" % (size, path))
    print("kit files compared: %d" % sum(1 for p in pieces if not p.from_recipe))

    failing = [f for f in findings if not f["unity_generated"]]
    review = [f for f in findings if f["unity_generated"]]
    print("Unity-generated files matching Unity-generated text of the export (review, don't fail): %d" % len(review))
    for f in review[:10]:
        print("  %s %s (%d) <- %s" % (f["kind"], f["where"], f["size"], f["source"]))
    print("game text found in what the kit writes: %d" % len(failing))
    for f in failing[:50]:
        print("  %-7s %s (%d) <- %s\n          %s" % (f["kind"], f["where"], f["size"], f["source"], f["sample"]))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(findings, out, indent=1)
    if failing:
        sys.exit(1)


if __name__ == "__main__":
    main()
