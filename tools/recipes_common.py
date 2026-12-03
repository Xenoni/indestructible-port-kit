"""Shared by make_recipes.py and apply_recipes.py: how text files are split into tokens.

A file is split line by line, and each line into tokens: runs of whitespace, identifiers, numbers and
single other characters. Tokens never cross a line, so the same file always gives the same tokens and a
recipe can point at "token N" of a file. Files are read as UTF-8 with surrogate escapes, so any byte
sequence survives a round trip unchanged.
"""
import hashlib
import re

TOKEN = re.compile(r"\s+|[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?[fF]?|.", re.S)
# What the published kit says differently from the maintainer's port: its app identifier. Applied by the
# maintainer tools (make_recipes.py, own_files.py collect) to the port's text before it goes in the kit.
KIT_REPLACEMENTS = (("com.xenon.indestructible.port", "com.example.indestructible"),)


def read_text(path):
    with open(path, "rb") as f:
        data = f.read()
    return data.decode("utf-8", "surrogateescape")


def write_text(path, text):
    with open(path, "wb") as f:
        f.write(text.encode("utf-8", "surrogateescape"))


def for_kit(text):
    for old, new in KIT_REPLACEMENTS:
        text = text.replace(old, new)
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
