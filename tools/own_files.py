#!/usr/bin/env python3
"""The port's own files: code and settings written for the port, which the kit ships as they are.

    python3 -I tools/own_files.py install <export>/ExportedProject
    python3 -I tools/own_files.py collect <port project>        (maintainer: refresh files/ from the port)

data/own_files.txt lists them, as paths inside the Unity project; the kit keeps them in files/ under the
same paths. Besides the port's new scripts and Unity 6 settings, the list has the .meta files (and so the
GUIDs) of the files other steps make: the icon from make_icons.py and the copies from move_files.py.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import UnsafePath, for_kit, read_text, safe_path, write_text  # noqa: E402

KIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TEXT = {".cs", ".json", ".asset", ".txt", ".meta", ".prefab", ".xml"}
FILES = os.path.join(KIT, "files")


def listed():
    with open(os.path.join(KIT, "data", "own_files.txt")) as f:
        return [line.strip() for line in f if line.strip()]


def copy(source, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("install", "collect"):
        sys.exit(__doc__)
    command, project = sys.argv[1:3]
    paths = listed()
    for rel in paths:
        if command == "install":
            copy(safe_path(FILES, rel), safe_path(project, rel))
        else:
            source, target = safe_path(project, rel), safe_path(FILES, rel)
            if os.path.splitext(rel)[1] in TEXT:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                write_text(target, for_kit(read_text(source)))
            else:
                copy(source, target)
    if command == "collect":
        wanted = set(paths)
        for folder, _, names in os.walk(FILES):
            for name in names:
                path = os.path.join(folder, name)
                if os.path.relpath(path, FILES) not in wanted:
                    os.remove(path)
    print("Own files %s: %d" % ("installed" if command == "install" else "collected", len(paths)))


if __name__ == "__main__":
    try:
        main()
    except UnsafePath as error:
        sys.exit("Stopped: %s. The kit's data may have been modified; get the kit again from its repository." % error)
