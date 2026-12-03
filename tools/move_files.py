#!/usr/bin/env python3
"""Rename, copy and delete the export's files the way the port has them (data/file_moves.json).

    python3 -I tools/move_files.py <export>/ExportedProject

- rename: the export has pairs of files whose names differ only in case (bumper_1_HI.png and
  bumper_1_hi.png). Windows and macOS can't keep both, so one of each pair gets a "_dup" suffix. Its
  .meta moves with it and keeps its GUID, so nothing that uses it changes.
- copy: a new file that starts as a copy of one of the export's, and that a recipe then edits. The copy's
  .meta comes with the kit's own files, since it needs a GUID of its own.
- delete: files the port doesn't use, with their .meta.

Safe to run again: whatever is already done is skipped.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import UnsafePath, safe_path  # noqa: E402

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    with open(os.path.join(KIT, "data", "file_moves.json")) as f:
        moves = json.load(f)
    done = skipped = missing = 0

    for old, new in moves["rename"].items():
        for suffix in ("", ".meta"):
            source, target = safe_path(root, old + suffix), safe_path(root, new + suffix)
            if os.path.exists(target) and not os.path.exists(source):
                skipped += 1
            elif os.path.exists(source) and not os.path.exists(target):
                os.rename(source, target)
                done += 1
            else:
                print("can't rename %s%s" % (old, suffix))
                missing += 1

    for source_rel, target_rel in moves["copy"].items():
        source, target = safe_path(root, source_rel), safe_path(root, target_rel)
        if os.path.exists(target):
            skipped += 1
        elif os.path.exists(source):
            shutil.copyfile(source, target)
            done += 1
        else:
            print("can't copy %s" % source_rel)
            missing += 1

    for rel in moves["delete"]:
        for suffix in ("", ".meta"):
            path = safe_path(root, rel + suffix)
            if os.path.exists(path):
                os.remove(path)
                done += 1
            else:
                skipped += 1

    print("Files moved, copied or deleted: %d, already done: %d, problems: %d" % (done, skipped, missing))
    if missing:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except UnsafePath as error:
        sys.exit("Stopped: %s. The kit's data may have been modified; get the kit again from its repository." % error)
