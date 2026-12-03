#!/usr/bin/env python3
"""Turn the export's triangle-strip meshes into triangle lists.

Unity 3.5 meshes may store submeshes as triangle strips (isTriStrip). Unity 6 reads every submesh as a
triangle list, so those meshes come out as stripes and broken maps. This rewrites each such submesh's
indices as a list and updates the submesh table to match.

    python3 -I tools/fix_meshes.py <export>/ExportedProject

Safe to run again: meshes that are already lists are skipped. Each file is replaced in one step.
"""
import os
import re
import struct
import sys

SUBMESH = re.compile(r"(  - firstByte: )(\d+)(\n    indexCount: )(\d+)(\n    isTriStrip: )(\d+)"
                     r"(\n    triangleCount: )(\d+)")
INDEX_BUFFER = re.compile(r"^(  m_IndexBuffer: )([0-9a-fA-F]*)$", re.M)


def strip_to_list(indices):
    triangles = []
    for i in range(len(indices) - 2):
        a, b, c = indices[i], indices[i + 1], indices[i + 2]
        if a == b or b == c or a == c:
            continue  # degenerate triangle, used to join strips
        # Every other triangle of a strip is wound the other way.
        triangles.extend((b, a, c) if i & 1 else (a, b, c))
    return triangles


def convert(text):
    """(new text, submeshes converted), or (None, reason) when the mesh is left as it is."""
    submeshes = list(SUBMESH.finditer(text))
    if not submeshes:
        return None, "no submeshes"
    if not any(int(m.group(6)) != 0 for m in submeshes):
        return None, "already lists"
    buffer_match = INDEX_BUFFER.search(text)
    if not buffer_match:
        return None, "no m_IndexBuffer"
    data = bytes.fromhex(buffer_match.group(2))
    if len(data) % 2:
        return None, "odd index buffer size"
    total = sum(int(m.group(4)) for m in submeshes)
    if total * 2 != len(data):
        return None, "index count doesn't match the buffer (%d vs %d bytes)" % (total * 2, len(data))
    new_buffer = bytearray()
    new_values = []
    for m in submeshes:
        first, count, strip = int(m.group(2)), int(m.group(4)), int(m.group(6))
        if first + count * 2 > len(data):
            return None, "submesh past the end of the buffer"
        indices = list(struct.unpack("<%dH" % count, data[first:first + count * 2]))
        if strip != 0:
            indices = strip_to_list(indices)
        new_values.append((len(new_buffer), len(indices), len(indices) // 3))
        new_buffer += struct.pack("<%dH" % len(indices), *indices)
    values = iter(new_values)

    def rewrite(m):
        first_byte, index_count, triangle_count = next(values)
        return "%s%d%s%d%s0%s%d" % (m.group(1), first_byte, m.group(3), index_count, m.group(5),
                                     m.group(7), triangle_count)

    text = SUBMESH.sub(rewrite, text)
    text = INDEX_BUFFER.sub(lambda m: m.group(1) + new_buffer.hex(), text, count=1)
    return text, sum(1 for m in submeshes if int(m.group(6)) != 0)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    root = sys.argv[1]
    found = converted = submeshes = already = problems = 0
    for folder, _, names in os.walk(os.path.join(root, "Assets")):
        for name in names:
            if not name.endswith(".asset"):
                continue
            path = os.path.join(folder, name)
            try:
                with open(path, encoding="utf-8", newline="") as f:
                    text = f.read()
            except (OSError, UnicodeDecodeError):
                continue
            if "isTriStrip:" not in text:
                continue
            found += 1
            new, info = convert(text)
            if new is None:
                if info == "already lists":
                    already += 1
                else:
                    problems += 1
                    print("left as it is, %s: %s" % (os.path.relpath(path, root), info))
                continue
            with open(path + ".tmp", "w", encoding="utf-8", newline="") as f:
                f.write(new)
            os.replace(path + ".tmp", path)
            converted += 1
            submeshes += info
    print("Meshes with isTriStrip: %d; converted: %d (%d submeshes); already lists: %d; left: %d"
          % (found, converted, submeshes, already, problems))


if __name__ == "__main__":
    main()
