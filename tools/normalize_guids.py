#!/usr/bin/env python3
"""Give a fresh AssetRipper export the GUIDs the port's recipes expect.

AssetRipper assigns random GUIDs on every export, so two exports of the same game differ in every .meta
file and in every reference between assets. Everything else comes out byte for byte the same. This tool
reads the GUID each exported file got, looks up the GUID the port uses for that path (data/guids.json),
and rewrites the .meta files and every reference to match. It also sets every .meta file's timeCreated,
which AssetRipper fills with the time of the export, to one fixed value; Unity doesn't use it.

    python3 -I tools/normalize_guids.py <export>/ExportedProject

Run it once, right after exporting. Files the table doesn't know keep their GUID.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import UnsafePath, safe_path  # noqa: E402

GUID_LINE = re.compile(r"^guid: ([0-9a-f]{32})$", re.M)
ANY_GUID = re.compile(rb"\b[0-9a-f]{32}\b")
TIME_CREATED = re.compile(rb"^timeCreated: \d+$", re.M)
FIXED_TIME = b"timeCreated: 0"
TEXT_EXTENSIONS = {".meta", ".asset", ".prefab", ".unity", ".mat", ".anim", ".controller", ".physicMaterial",
                   ".cubemap", ".flare", ".guiskin", ".fontsettings", ".mask", ".overrideController",
                   ".renderTexture", ".lighting", ".playable", ".signal", ".spriteatlas", ".terrainlayer"}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    table_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "guids.json")
    with open(table_path) as f:
        wanted = json.load(f)

    mapping = {}
    for rel, guid in wanted.items():
        meta = safe_path(root, rel + ".meta")
        if not os.path.isfile(meta):
            continue
        with open(meta, errors="replace") as f:
            found = GUID_LINE.search(f.read())
        if found and found.group(1) != guid:
            mapping[found.group(1).encode()] = guid.encode()
    rewritten = 0
    for folder, _, names in os.walk(root):
        for name in names:
            if os.path.splitext(name)[1] not in TEXT_EXTENSIONS:
                continue
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                data = f.read()
            new = ANY_GUID.sub(lambda m: mapping.get(m.group(0), m.group(0)), data) if mapping else data
            if name.endswith(".meta"):
                new = TIME_CREATED.sub(FIXED_TIME, new)
            if new != data:
                with open(path, "wb") as f:
                    f.write(new)
                rewritten += 1
    print("GUIDs remapped: %d; files rewritten: %d" % (len(mapping), rewritten))


if __name__ == "__main__":
    try:
        main()
    except UnsafePath as error:
        sys.exit("Stopped: %s. The kit's data may have been modified; get the kit again from its repository." % error)
