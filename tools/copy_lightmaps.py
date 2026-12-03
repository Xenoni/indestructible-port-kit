#!/usr/bin/env python3
"""Copy each map's baked lightmaps to Assets/Resources/LegacyLightmaps/<scene>/<n>.png.

Unity 6 ignores the lightmap list that Unity 3.5 scenes keep in their LightmapSettings object, so the
port loads the textures itself at runtime (Compat/LegacyLightmaps.cs). This tool finds the textures each
scene lists, in order, and copies them where that code looks for them.

    python3 -I tools/copy_lightmaps.py <export>/ExportedProject

Safe to run again: files already in place are left alone.
"""
import glob
import os
import re
import shutil
import sys

GUID = re.compile(r"guid:\s*([0-9a-f]{32})")
LIGHTMAP_REF = re.compile(r"m_Lightmap:\s*\{fileID:\s*-?\d+,\s*guid:\s*([0-9a-f]{32})")
OBJECT_START = re.compile(r"(?m)^(?=--- !u!)")


def guid_to_path(assets):
    table = {}
    for folder, _, names in os.walk(assets):
        for name in names:
            if name.endswith(".meta"):
                with open(os.path.join(folder, name), encoding="utf-8", errors="ignore") as f:
                    found = GUID.search(f.read(600))
                if found:
                    table[found.group(1)] = os.path.join(folder, name[:-5])
    return table


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    assets = os.path.join(sys.argv[1], "Assets")
    paths = guid_to_path(assets)
    copied = present = missing = 0
    for scene in sorted(glob.glob(os.path.join(assets, "**", "*.unity"), recursive=True)):
        with open(scene, encoding="utf-8", errors="ignore") as f:
            objects = OBJECT_START.split(f.read())
        settings = [o for o in objects if o.startswith("--- !u!157 ")]  # LightmapSettings
        if not settings:
            continue
        refs = LIGHTMAP_REF.findall(settings[0])
        if not refs:
            continue
        name = os.path.splitext(os.path.basename(scene))[0]
        out_dir = os.path.join(assets, "Resources", "LegacyLightmaps", name)
        os.makedirs(out_dir, exist_ok=True)
        for index, guid in enumerate(refs):
            source = paths.get(guid)
            target = os.path.join(out_dir, "%d.png" % index)
            if not source or not os.path.exists(source):
                print("missing: lightmap %d of %s (guid %s)" % (index, name, guid))
                missing += 1
                continue
            with open(source, "rb") as f:
                data = f.read()
            if os.path.exists(target):
                with open(target, "rb") as f:
                    if f.read() == data:
                        present += 1
                        continue
            shutil.copyfile(source, target + ".tmp")
            os.replace(target + ".tmp", target)
            copied += 1
    print("Lightmaps copied: %d, already in place: %d, missing: %d" % (copied, present, missing))
    if missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
