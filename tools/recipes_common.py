"""Shared by make_recipes.py and apply_recipes.py: how text files are split into tokens.

A file is split line by line, and each line into tokens: runs of whitespace, identifiers, numbers and
single other characters. Tokens never cross a line, so the same file always gives the same tokens and a
recipe can point at "token N" of a file. Files are read as UTF-8 with surrogate escapes, so any byte
sequence survives a round trip unchanged.
"""
import hashlib
import os
import re

TOKEN = re.compile(r"\s+|[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?[fF]?|.", re.S)
# What the published kit says differently from the maintainer's port: its app identifier. Applied by the
# maintainer tools (make_recipes.py, own_files.py collect) to the port's text before it goes in the kit.
KIT_REPLACEMENTS = (("com.xenon.indestructible.port", "com.example.indestructible"),)
# The maintainer's builds may set scripting defines (in ProjectSettings.asset) for options the kit leaves
# off, such as PORT_FREE_SHOP and PORT_MAX_STATS. The kit's project sets none.
KIT_PATTERNS = ((re.compile(r"^(  scriptingDefineSymbols:)\n(?:    [^\n]*\n)+", re.M), r"\1 {}\n"),)


def read_text(path):
    with open(path, "rb") as f:
        data = f.read()
    return data.decode("utf-8", "surrogateescape")


def write_text(path, text):
    with open(path, "wb") as f:
        f.write(text.encode("utf-8", "surrogateescape"))


class UnsafePath(ValueError):
    """A path from the kit's data that would leave the folder it names a file in."""


def safe_path(root, rel):
    """root/rel for a path taken from the kit's data (recipes, data/*.json, data/*.txt).

    The kit's data only ever names files inside the project, so a path that is empty, absolute, has a
    drive or a ".." part, or resolves (through links) outside root is refused: a modified kit must not
    be able to write, copy or delete anything else on the user's computer.
    """
    if not isinstance(rel, str) or not rel:
        raise UnsafePath("path outside the project: %r" % (rel,))
    parts = rel.replace("\\", "/").split("/")
    if os.path.isabs(rel) or rel[:1] in ("/", "\\") or re.match(r"^[A-Za-z]:", rel) or ".." in parts:
        raise UnsafePath("path outside the project: %r" % rel)
    base = os.path.realpath(root)
    real = os.path.realpath(os.path.join(base, rel))
    if not real.startswith(base + os.sep):
        raise UnsafePath("path outside the project: %r" % rel)
    return os.path.join(root, rel)


def for_kit(text):
    for old, new in KIT_REPLACEMENTS:
        text = text.replace(old, new)
    for pattern, new in KIT_PATTERNS:
        text = pattern.sub(new, text)
    return text


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


def split_lines(text):
    return text.splitlines(keepends=True)


def tokenize_line(line):
    return TOKEN.findall(line)


def tokenize(text):
    """Tokens of the whole file, and the index of each line's first token."""
    tokens = []
    line_starts = []
    for line in split_lines(text):
        line_starts.append(len(tokens))
        tokens.extend(tokenize_line(line))
    line_starts.append(len(tokens))
    return tokens, line_starts
