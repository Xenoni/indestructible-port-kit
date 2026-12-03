#!/usr/bin/env python3
"""Give the export's same-named assets the names the port expects.

When several assets share a name (dozens of meshes called "Mesh", clips called "Take 001"), AssetRipper
numbers them: Mesh.asset, Mesh_0.asset, Mesh_1.asset... in the order it happens to read the game's files,
which depends on the disk. So two exports can give the same mesh different names, and every later step
(GUIDs, recipes) would land on the wrong file. This step tells the files apart and renames them to the
names in data/canonical_names.json.

    python3 -I tools/canonical_names.py apply <export>/ExportedProject
    python3 -I tools/canonical_names.py record <reference export>/ExportedProject   (maintainer)

Each file has two fingerprints, both independent of the export's random GUIDs:
  - its content, with each GUID replaced by the path of the file it points to;
  - who points to it: the files and objects in them that use it. This tells apart files with the same
    content (some meshes are exact copies), which scenes still use one by one.
Files that point to other same-named files are recognised once those are in place, so the renaming runs
in passes. Each file's .meta moves with it. Run it right after exporting, before normalize_guids.py.
"""
import collections
import hashlib
import json
import os
import re
import sys

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TABLE = os.path.join(KIT, "data", "canonical_names.json")
GUID_REF = re.compile(rb"guid: ([0-9a-f]{32})")
META_GUID = re.compile(r"^guid: ([0-9a-f]{32})$", re.M)
DOC_HEADER = re.compile(rb"^--- !u!\d+ &-?\d+", re.M)
NUMBERED = re.compile(r"^(.*?)(?:_\d+)*$")  # "wheel_0_0" belongs with "wheel"
REFERRING = {".unity", ".prefab", ".mat", ".asset", ".anim", ".controller", ".physicMaterial"}


def all_files(root):
    found = []
    for folder, _, names in os.walk(os.path.join(root, "Assets")):
        for name in names:
            if not name.endswith(".meta"):
                found.append(os.path.relpath(os.path.join(folder, name), root).replace(os.sep, "/"))
    return found


def groups(paths):
    """Files in the same folder with the same type whose names differ only in _N suffixes."""
    by_key = collections.defaultdict(list)
    for rel in paths:
        folder, name = rel.rsplit("/", 1)
        stem, ext = os.path.splitext(name)
        by_key[(folder, NUMBERED.match(stem).group(1), ext)].append(rel)
    return [sorted(members) for members in by_key.values() if len(members) > 1]


def guid_paths(root):
    table = {}
    for folder, _, names in os.walk(os.path.join(root, "Assets")):
        for name in names:
            if name.endswith(".meta"):
                with open(os.path.join(folder, name), errors="replace") as f:
                    found = META_GUID.search(f.read(600))
                if found:
                    path = os.path.join(folder, name[:-5])
                    table[found.group(1).encode()] = os.path.relpath(path, root).replace(os.sep, "/").encode()
    return table


def content_print(root, rel, paths):
    with open(os.path.join(root, rel), "rb") as f:
        data = f.read()
    data = GUID_REF.sub(lambda m: b"guid: " + paths.get(m.group(1), m.group(1)), data)
    return hashlib.sha256(data).hexdigest()


def referrer_prints(root, paths):
    """For each file path: a fingerprint of the (file, object) pairs that point to it."""
    users = collections.defaultdict(list)
    for rel in all_files(root):
        if os.path.splitext(rel)[1] not in REFERRING:
            continue
        with open(os.path.join(root, rel), "rb") as f:
            data = f.read()
        if b"guid: " not in data:
            continue
        starts = [m.start() for m in DOC_HEADER.finditer(data)] + [len(data)]
        for begin, end in zip([0] + starts[:-1], starts):
            header = DOC_HEADER.match(data, begin)
            owner = header.group(0).decode() if header else ""
            for found in GUID_REF.finditer(data, begin, end):
                target = paths.get(found.group(1))
                if target:
                    users[target.decode()].append("%s|%s" % (rel, owner))
    return {target: hashlib.sha256("\n".join(sorted(entries)).encode()).hexdigest()
            for target, entries in users.items()}


def record(root):
    paths = guid_paths(root)
    referrers = referrer_prints(root, paths)
    table = {}
    for members in groups(all_files(root)):
        for rel in members:
            table[rel] = [content_print(root, rel, paths), referrers.get(rel, "")]
    with open(TABLE, "w") as f:
        json.dump(dict(sorted(table.items())), f, indent=0)
    print("Recorded %d same-named files" % len(table))


def rename_all(root, moves):
    """Rename current -> wanted for every pair, through temporary names so no file is overwritten."""
    for current in moves:
        for suffix in ("", ".meta"):
            source = os.path.join(root, current + suffix)
            if os.path.exists(source):
                os.rename(source, source + ".renaming")
    for current, wanted in moves.items():
        for suffix in ("", ".meta"):
            source = os.path.join(root, current + suffix + ".renaming")
            if os.path.exists(source):
                os.rename(source, os.path.join(root, wanted + suffix))


def plan(root, wanted, use_referrers):
    """current path -> wanted path for the files that can be placed now."""
    paths = guid_paths(root)
    referrers = referrer_prints(root, paths) if use_referrers else {}
    moves = {}
    for members in groups(all_files(root)):
        prints = {rel: content_print(root, rel, paths) for rel in members}
        candidates = collections.defaultdict(list)
        for rel in members:
            if rel in wanted:
                candidates[wanted[rel][0]].append(rel)
        for digest, targets in candidates.items():
            current = sorted(rel for rel in members if prints[rel] == digest)
            if len(targets) == 1 and len(current) == 1:
                pairs = [(current[0], targets[0])]
            elif not use_referrers:
                continue  # same content: wait until the files that use them are in place
            else:
                pairs = []
                left = sorted(targets)
                for rel in current:
                    match = [t for t in left if wanted[t][1] == referrers.get(rel, "")]
                    if match:
                        pairs.append((rel, match[0]))
                        left.remove(match[0])
                rest = [rel for rel in current if rel not in {p[0] for p in pairs}]
                pairs.extend(zip(rest, left))  # truly interchangeable: any order will do
            for rel, target in pairs:
                if rel != target:
                    moves[rel] = target
    # A file may only take a name that is free or whose holder moves away in the same pass.
    while True:
        blocked = [rel for rel, target in moves.items()
                   if target not in moves and os.path.exists(os.path.join(root, target))]
        if not blocked:
            return moves
        for rel in blocked:
            del moves[rel]


def apply(root):
    with open(TABLE) as f:
        wanted = json.load(f)
    total = 0
    for use_referrers in (False, True):
        for _ in range(10):
            moves = plan(root, wanted, use_referrers)
            if not moves:
                break
            rename_all(root, moves)
            total += len(moves)
    paths = guid_paths(root)
    referrers = referrer_prints(root, paths)
    wrong = [rel for rel, (digest, users) in wanted.items()
             if not os.path.exists(os.path.join(root, rel)) or content_print(root, rel, paths) != digest]
    unsure = [rel for rel, (digest, users) in wanted.items()
              if rel not in wrong and referrers.get(rel, "") != users]
    print("Same-named files renamed: %d; not matching the port: %d; same content, other users: %d"
          % (total, len(wrong), len(unsure)))
    for rel in (wrong + unsure)[:20]:
        print("  " + rel)
    if wrong:
        sys.exit(1)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("apply", "record"):
        sys.exit(__doc__)
    (apply if sys.argv[1] == "apply" else record)(sys.argv[2])


if __name__ == "__main__":
    main()
