#!/usr/bin/env python3
"""Make the port's app icons from the iTunesArtwork file of your own copy of the game.

    python3 -I tools/make_icons.py <iTunesArtwork> <export>/ExportedProject <ios icons folder>

iTunesArtwork is the 600x600 picture at the top of the IPA, next to Payload/. This writes:
  - Assets/Texture2D/IndestructibleAppIcon.jpg (512x512), the icon Unity's player settings use for every
    platform; its .meta comes with the kit's own files;
  - the iOS icons the Xcode project needs (Icon-*.png and IndestructibleHomeIcon.png) into
    <ios icons folder>, which the iOS build steps copy into the app.

The kit ships no artwork: every icon is made from the file you give it. Needs Pillow.
"""
import os
import struct
import sys
import zlib

from PIL import Image

UNITY_ICON = ("Assets/Texture2D/IndestructibleAppIcon.jpg", 512)
IOS_ICONS = {
    "IndestructibleHomeIcon.png": 180,
    "Icon-Store-1024.png": 1024,
    "Icon-iPhone-180.png": 180,
    "Icon-iPhone-120.png": 120,
    "Icon-iPhone-Spotlight-120.png": 120,
    "Icon-iPhone-Spotlight-80.png": 80,
    "Icon-iPhone-Settings-87.png": 87,
    "Icon-iPhone-Settings-58.png": 58,
    "Icon-iPhone-Settings-29.png": 29,
    "Icon-iPhone-Notification-60.png": 60,
    "Icon-iPhone-Notification-40.png": 40,
    "Icon-iPad-167.png": 167,
    "Icon-iPad-152.png": 152,
    "Icon-iPad-76.png": 76,
    "Icon-iPad-Spotlight-80.png": 80,
    "Icon-iPad-Spotlight-40.png": 40,
    "Icon-iPad-Settings-58.png": 58,
    "Icon-iPad-Settings-29.png": 29,
    "Icon-iPad-Notification-40.png": 40,
    "Icon-iPad-Notification-20.png": 20,
}


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Largest Apple-optimized PNG read: app icons are at most 1024x1024.
MAX_CGBI_SIDE = 4096


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_cgbi(path):
    """An Apple-optimized PNG (the CgBI kind Xcode puts in iOS apps), or None for any other file.

    Pillow can't read these: the image data is raw deflate without zlib's header, pixels are BGR(A),
    and colour is premultiplied by alpha. The app icons of a copy without iTunesArtwork are such files.
    """
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(PNG_SIGNATURE) or data[12:16] != b"CgBI":
        return None
    pos, header, idat = 8, None, []
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if header is None:
        raise ValueError("%s: no image header" % path)
    width, height, depth, colour, _, _, interlace = header
    channels = {2: 3, 6: 4}.get(colour)
    if depth != 8 or channels is None or interlace or not (0 < width <= MAX_CGBI_SIDE and 0 < height <= MAX_CGBI_SIDE):
        raise ValueError("%s: an Apple PNG this tool can't read (%dx%d, depth %d, colour %d)" % (path, width, height, depth, colour))
    stride = width * channels
    size = height * (stride + 1)
    raw = zlib.decompressobj(-15).decompress(b"".join(idat), size)  # never more than the image needs
    if len(raw) < size:
        raise ValueError("%s: truncated image data" % path)
    pixels = bytearray(height * stride)
    previous = bytearray(stride)
    for y in range(height):
        kind = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            left = line[i - channels] if i >= channels else 0
            up = previous[i]
            if kind == 1:
                line[i] = (line[i] + left) & 255
            elif kind == 2:
                line[i] = (line[i] + up) & 255
            elif kind == 3:
                line[i] = (line[i] + (left + up) // 2) & 255
            elif kind == 4:
                line[i] = (line[i] + paeth(left, up, previous[i - channels] if i >= channels else 0)) & 255
            elif kind != 0:
                raise ValueError("%s: bad row filter %d" % (path, kind))
        pixels[y * stride:(y + 1) * stride] = line
        previous = line
    for i in range(0, len(pixels), channels):
        blue, green, red = pixels[i], pixels[i + 1], pixels[i + 2]
        alpha = pixels[i + 3] if channels == 4 else 255
        if 0 < alpha < 255:
            red, green, blue = (min(255, c * 255 // alpha) for c in (red, green, blue))
        pixels[i], pixels[i + 1], pixels[i + 2] = red, green, blue
    return Image.frombytes("RGBA" if channels == 4 else "RGB", (width, height), bytes(pixels))


def open_artwork(path):
    return read_cgbi(path) or Image.open(path)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    artwork, project, ios_folder = sys.argv[1:4]
    # iOS rejects app icons with transparency, so the picture is flattened to RGB.
    source = open_artwork(artwork).convert("RGB")
    if source.width != source.height:
        sys.exit("iTunesArtwork should be square, this one is %dx%d" % source.size)

    def resized(size):
        return source if source.width == size else source.resize((size, size), Image.LANCZOS)

    path = os.path.join(project, UNITY_ICON[0])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    resized(UNITY_ICON[1]).save(path, "JPEG", quality=92)
    os.makedirs(ios_folder, exist_ok=True)
    for name, size in IOS_ICONS.items():
        resized(size).save(os.path.join(ios_folder, name), "PNG")
    print("Icons written: 1 for Unity, %d for iOS (from a %dx%d picture)"
          % (len(IOS_ICONS), source.width, source.height))


if __name__ == "__main__":
    main()
