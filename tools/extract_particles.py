#!/usr/bin/env python3
"""Step 1 of 2 of the particle conversion: take the legacy particle emitters out of the effect prefabs.

Unity 3.5 effects use three components (EllipsoidParticleEmitter, ParticleAnimator, ParticleRenderer)
that Unity 6 no longer has: it drops them on load and the effect emits nothing (Mantis nitro, smoke and
fire on damaged vehicles, sparks, flashes, snow and sand dust, laser hits).

    python3 -I tools/extract_particles.py <export>/ExportedProject <particles.json>

For each prefab in data/particle_prefabs.txt this saves the settings of those components to the JSON
file and removes them from the prefab. Step 2 runs in Unity (unity/ConvertLegacyParticles.cs) and gives
each object an equivalent ParticleSystem.

Safe to run again: a prefab with no legacy emitters left is skipped, and the JSON from the first run is
kept.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import UnsafePath, safe_path  # noqa: E402

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LEGACY = {"15": "emitter", "12": "animator", "26": "renderer"}  # Unity class IDs
HEADER = re.compile(r"(?m)^(--- !u!\d+ &-?\d+.*\n)")
HEADER_IDS = re.compile(r"--- !u!(\d+) &(-?\d+)")


def color(value):
    value = int(value)
    return {"r": (value & 0xFF) / 255.0, "g": ((value >> 8) & 0xFF) / 255.0,
            "b": ((value >> 16) & 0xFF) / 255.0, "a": ((value >> 24) & 0xFF) / 255.0}


def vector(text):
    found = dict(re.findall(r"(\w+): (-?[\d.eE+-]+)", text or ""))
    return {axis: float(found.get(axis, 0)) for axis in "xyz"}


def field(doc, name, default=None):
    found = re.search(r"\n  " + re.escape(name) + r": (.*)", doc)
    return found.group(1).strip() if found else default


def flag(doc, name, default="0"):
    return field(doc, name, default) == "1"


def guid_paths(root):
    table = {}
    for folder, _, names in os.walk(os.path.join(root, "Assets")):
        for name in names:
            if name.endswith(".meta"):
                with open(os.path.join(folder, name), errors="replace") as f:
                    found = re.search(r"guid: (\w+)", f.read(600))
                if found:
                    path = os.path.join(folder, name[:-5])
                    table[found.group(1)] = os.path.relpath(path, root).replace(os.sep, "/")
    return table


def describe(prefab, path, parts, materials):
    emitter, animator, renderer = parts.get("15"), parts.get("12"), parts.get("26")
    item = {
        "prefab": prefab, "path": path,
        "emit": flag(emitter, "m_Emit"),
        "minSize": float(field(emitter, "minSize", 0.1)), "maxSize": float(field(emitter, "maxSize", 0.1)),
        "minEnergy": float(field(emitter, "minEnergy", 1)), "maxEnergy": float(field(emitter, "maxEnergy", 1)),
        "minEmission": float(field(emitter, "minEmission", 10)),
        "maxEmission": float(field(emitter, "maxEmission", 10)),
        "worldVelocity": vector(field(emitter, "worldVelocity")),
        "localVelocity": vector(field(emitter, "localVelocity")),
        "rndVelocity": vector(field(emitter, "rndVelocity")),
        "angularVelocity": float(field(emitter, "angularVelocity", 0)),
        "rndAngularVelocity": float(field(emitter, "rndAngularVelocity", 0)),
        "rndRotation": flag(emitter, "rndRotation"),
        "worldSpace": flag(emitter, "Simulate in Worldspace?", "1"),
        "oneShot": flag(emitter, "m_OneShot"),
        "ellipsoid": vector(field(emitter, "m_Ellipsoid")),
    }
    if animator is not None:
        item.update({
            "animateColor": flag(animator, "Does Animate Color?"),
            "colors": [color(re.search(r"colorAnimation\[%d\]:\n\s+serializedVersion: \d+\n\s+rgba: (\d+)" % i,
                                       animator).group(1)) for i in range(5)],
            "sizeGrow": float(field(animator, "sizeGrow", 0)),
            "force": vector(field(animator, "force")), "rndForce": vector(field(animator, "rndForce")),
            "damping": float(field(animator, "damping", 1)),
            "autodestruct": flag(animator, "autodestruct"),
        })
    if renderer is not None:
        guids = re.findall(r"guid: (\w+), type: 2", renderer)
        tiles = re.search(r"x Tile: (\d+)\n\s+y Tile: (\d+)\n\s+cycles: (\S+)", renderer)
        item.update({
            "renderMode": int(field(renderer, "m_StretchParticles", 0)),
            "lengthScale": float(field(renderer, "m_LengthScale", 2)),
            "velocityScale": float(field(renderer, "m_VelocityScale", 0)),
            "cameraVelocityScale": float(field(renderer, "m_CameraVelocityScale", 0)),
            "maxParticleSize": float(field(renderer, "m_MaxParticleSize", 0.25)),
            "material": materials.get(guids[0], "") if guids else "",
            "xTile": int(tiles.group(1)) if tiles else 1, "yTile": int(tiles.group(2)) if tiles else 1,
            "cycles": float(tiles.group(3)) if tiles else 1,
        })
    return item


def extract(root, prefab, materials):
    path = safe_path(root, prefab)
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    pieces = HEADER.split(text)
    head, docs = pieces[0], [(pieces[i], pieces[i + 1]) for i in range(1, len(pieces), 2)]
    names, parent_of, object_of, transform_of = {}, {}, {}, {}
    for header, doc in docs:
        cls, file_id = HEADER_IDS.match(header).groups()
        if cls == "1":  # GameObject
            names[file_id] = field(doc, "m_Name", "")
        elif cls == "4":  # Transform
            owner = re.search(r"m_GameObject: \{fileID: (-?\d+)", doc).group(1)
            parent_of[file_id] = re.search(r"m_Father: \{fileID: (-?\d+)", doc).group(1)
            object_of[file_id], transform_of[owner] = owner, file_id

    def hierarchy_path(game_object):
        parts, transform = [], transform_of.get(game_object)
        while transform and transform != "0":
            parts.append(names[object_of[transform]])
            transform = parent_of.get(transform)
        return "/".join(reversed(parts[:-1]))  # relative to the root, as Transform.Find wants

    by_object, removed = {}, set()
    for header, doc in docs:
        cls, file_id = HEADER_IDS.match(header).groups()
        if cls in LEGACY:
            owner = re.search(r"m_GameObject: \{fileID: (-?\d+)", doc).group(1)
            by_object.setdefault(owner, {})[cls] = doc
            removed.add(file_id)
    items = [describe(prefab, hierarchy_path(owner), parts, materials)
             for owner, parts in by_object.items() if "15" in parts]

    kept = [head]
    for header, doc in docs:
        file_id = HEADER_IDS.match(header).group(2)
        if file_id in removed:
            continue
        if header.startswith("--- !u!1 "):
            doc = re.sub(r"(?m)^  - (?:\d+|component): \{fileID: (-?\d+)\}\n",
                         lambda m: "" if m.group(1) in removed else m.group(0), doc)
        kept.append(header + doc)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("".join(kept))
    os.replace(path + ".tmp", path)
    return items


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    root, out = sys.argv[1:3]
    with open(os.path.join(KIT, "data", "particle_prefabs.txt")) as f:
        prefabs = [line.strip() for line in f if line.strip()]
    materials = guid_paths(root)
    items = []
    for prefab in prefabs:
        with open(safe_path(root, prefab), encoding="utf-8", errors="replace") as f:
            if not re.search(r"(?m)^--- !u!15 ", f.read()):
                continue
        items.extend(extract(root, prefab, materials))
    if not items:
        print("No legacy emitters left: already extracted.")
        return
    with open(out, "w") as f:
        json.dump({"items": items}, f, indent=1)
    print("Legacy emitters extracted: %d from %d prefabs -> %s"
          % (len(items), len({i["prefab"] for i in items}), out))


if __name__ == "__main__":
    try:
        main()
    except UnsafePath as error:
        sys.exit("Stopped: %s. The kit's data may have been modified; get the kit again from its repository." % error)
