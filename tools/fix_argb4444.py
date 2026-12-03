#!/usr/bin/env python3
"""Fix the colours of textures that were ARGB4444 in the game (Unity texture format 2).

AssetRipper 2.0.0 writes those PNGs with their channels rotated: red is stored in the alpha slot, green
in red, blue in green and alpha in blue. Gold coins show up magenta and some icons purple. The texture's
.meta keeps the original format, so the affected files are found by it, not by a list.

    python3 -I tools/fix_argb4444.py <export>/ExportedProject

Needs Pillow. Running it twice would rotate the channels again, so it leaves a stamp file in the export
(.port-kit/argb4444.done) and does nothing if the stamp is there.
"""
import os
import re
import sys

from PIL import Image

FORMAT = re.compile(r"^  textureFormat: (-?\d+)\s*$", re.M)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    stamp = os.path.join(root, ".port-kit", "argb4444.done")
    if os.path.exists(stamp):
        print("ARGB4444 textures were already fixed in this export.")
        return
    fixed = 0
    for folder, _, names in os.walk(os.path.join(root, "Assets")):
        for name in names:
            if not name.endswith(".png"):
                continue
            path = os.path.join(folder, name)
            meta = path + ".meta"
            if not os.path.isfile(meta):
                continue
            with open(meta) as f:
                found = FORMAT.search(f.read())
            if not found or found.group(1) != "2":
                continue
            stored = Image.open(path).convert("RGBA").split()
            # The R, G, B, A slots hold the true green, blue, alpha and red.
            red, green, blue, alpha = stored[3], stored[0], stored[1], stored[2]
            Image.merge("RGBA", (red, green, blue, alpha)).save(path)
            fixed += 1
    os.makedirs(os.path.dirname(stamp), exist_ok=True)
    with open(stamp, "w") as f:
        f.write("%d\n" % fixed)
    print("ARGB4444 textures fixed: %d" % fixed)


if __name__ == "__main__":
    main()
