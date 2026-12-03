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
import sys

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


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    artwork, project, ios_folder = sys.argv[1:4]
    # iOS rejects app icons with transparency, so the picture is flattened to RGB.
    source = Image.open(artwork).convert("RGB")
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
