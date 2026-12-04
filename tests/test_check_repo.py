"""Tests for tools/check_repo.py with made-up files.

    python3 -I -m unittest discover -s tests
"""
import base64
import json
import os
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from check_repo import check, from_archive  # noqa: E402

RECIPE = json.dumps({"path": "Assets/Scripts/A.cs", "base": "a" * 64, "result": "b" * 64,
                     "ops": [{"at": 1, "del": 0, "ins": ["// ours\n", [3, 9], ["Assets/Scripts/B.cs", 1, 4]]}]})
GOOD = {
    "README.md": b"# Kit\n",
    "tools/tool.py": b"print('hi')\n",
    "recipes/Assets/Scripts/A.cs.json": RECIPE.encode(),
    "files/Assets/Scripts/Compat/Mine.cs": b"public class Mine {}\n",
    "files/Assets/Texture2D/Icon.jpg.meta": b"fileFormatVersion: 2\nguid: 0123456789abcdef0123456789abcdef\n",
    "data/own_files.txt": b"Assets/Scripts/Compat/Mine.cs\nAssets/Texture2D/Icon.jpg.meta\n"
                          b"ProjectSettings/Physics2DSettings.asset\n",
    "requirements.txt": b"pillow>=11.3  # icons\n",
    "files/ProjectSettings/Physics2DSettings.asset": b"m_LayerCollisionMatrix: " + b"f" * 512 + b"\n",
}


def problems(extra=None, drop=(), tree=None):
    files = dict(GOOD)
    for name in drop:
        files.pop(name)
    files.update(extra or {})
    return check(files, tree)


def paths(found):
    return {path for path, _ in found}


class CheckRepoTests(unittest.TestCase):
    def test_the_good_kit_passes(self):
        self.assertEqual(problems(), [])

    def test_game_and_binary_files_are_refused(self):
        for name, data in (("Indestructible.ipa", b"PK\x03\x04rest"), ("files/Assets/Hull.png", b"\x89PNG\r\n"),
                           ("files/Assets/Plugins/Photon3Unity3D.dll", b"MZ\x90\x00"),
                           ("data/bundle.unity3d", b"UnityFS\x00"), ("docs/music.ogg", b"OggS"),
                           ("Payload/game.app/Info.plist", b"<plist/>")):
            with self.subTest(name=name):
                self.assertIn(name, paths(problems({name: data})))

    def test_disguised_files_are_refused(self):
        for name, data in (("docs/notes.md", b"PK\x03\x04hidden zip"), ("data/extra.json", b"\x7fELF\x02"),
                           ("data/level.png.json", b"{}"), ("tools/blob.py", b"x = 1\n\x00\x01\x02")):
            with self.subTest(name=name):
                self.assertIn(name, paths(problems({name: data})))

    def test_encoded_blobs_are_refused(self):
        blob = base64.b64encode(os.urandom(600))
        for name, data in (("data/extra.json", b'{"x": "' + blob + b'"}'),
                           ("docs/a.md", b"![x](data:image/png;" b"base64,iVBORw0KGgo=)"),
                           ("data/hex.txt", os.urandom(200).hex().encode())):
            with self.subTest(name=name):
                self.assertIn(name, paths(problems({name: data})))

    def test_lfs_submodules_links_and_keys_are_refused(self):
        found = problems({"data/big.json": b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\n",
                          ".gitattributes": b"*.png filter=lfs diff=lfs merge=lfs -text\n",
                          ".gitmodules": b"[submodule \"game\"]\n",
                          # Split so that this test file doesn't itself look like a key to the checks.
                          "tools/key.py": b"K = '''-----BEGIN OPENSSH PRIVATE" b" KEY-----\nabc\n'''\n"},
                         tree=[("160000", "vendor/game"), ("120000", "tools/link.py")])
        self.assertTrue({"data/big.json", ".gitattributes", ".gitmodules", "tools/key.py", "vendor/game",
                         "tools/link.py"} <= paths(found))

    def test_unknown_places_and_secret_names_are_refused(self):
        for name in ("game/notes.txt", "files/Assets/Scripts/x.dll.txt", "credentials.json", ".env",
                     "ExportedProject/Assets/a.cs", "tools/sign.mobileprovision"):
            with self.subTest(name=name):
                self.assertIn(name, paths(problems({name: b"text\n"})))

    def test_bad_recipes_are_refused(self):
        bad = {
            "recipes/Assets/Scripts/C.cs.json": b'{"path": "../../etc/passwd", "base": "", "result": "", "ops": []}',
            "recipes/Assets/Scripts/D.cs.json": json.dumps({"path": "Assets/Scripts/D.cs", "base": "a" * 64,
                                                            "result": "b" * 64, "ops": [{"at": 0, "del": 0,
                                                            "ins": [["Assets/Textures/hull.png", 0, 9]]}]}).encode(),
            "recipes/Assets/Scripts/E.cs.json": json.dumps({"path": "Assets/Scripts/Other.cs", "base": "a" * 64,
                                                            "result": "b" * 64, "ops": []}).encode(),
            "recipes/Assets/Scripts/F.cs.json": b"not json",
        }
        self.assertEqual(set(bad), paths(problems(bad)) & set(bad))

    def test_own_artwork_is_accepted_and_checked(self):
        svg = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><title>t</title>'
               b'<defs><linearGradient id="g"><stop offset="0" stop-color="#000"/></linearGradient></defs>'
               b'<rect width="10" height="10" fill="url(#g)"/></svg>')
        self.assertEqual(problems({"docs/media/banner.svg": svg}), [])
        bad = {
            "docs/media/script.svg": svg.replace(b"<title>t</title>", b"<script>alert(1)</script>"),
            "docs/media/picture.svg": svg.replace(b"<title>t</title>", b'<image href="game.png"/>'),
            "docs/media/remote.svg": svg.replace(b"url(#g)", b"url(https://example.com/x.svg#g)"),
            "docs/media/handler.svg": svg.replace(b"<rect ", b'<rect onload="x()" '),
            "docs/media/styled.svg": svg.replace(b"<title>t</title>", b"<style>@import 'x.css';</style>"),
            "docs/media/entity.svg": b'<!DOCTYPE svg [<!ENTITY a "b">]>' + svg,
            "docs/media/broken.svg": svg[:-6],
            "docs/screenshot.svg": svg,
            "docs/media/shot.png.svg": svg,
        }
        found = problems(bad)
        self.assertEqual(sorted(set(paths(found))), sorted(bad))

    def test_setup_screenshots_are_accepted_and_checked(self):
        def png(*chunks, after=b""):
            out = b"\x89PNG\r\n\x1a\n"
            for kind, body in chunks:
                out += struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
            return out + after
        ihdr = (b"IHDR", struct.pack(">IIBBBBB", 1040, 700, 8, 3, 0, 0, 0))
        image = [ihdr, (b"PLTE", b"\x00\x00\x00"), (b"IDAT", zlib.compress(b"\x00" * 64)), (b"IEND", b"")]
        good = "docs/media/setup/linux-01-welcome.png"
        self.assertEqual(problems({good: png(*image)}), [])
        bad = {
            "a name not on the list": ("docs/media/setup/linux-07-hull.png", png(*image)),
            "outside the folder": ("docs/media/linux-01-welcome.png", png(*image)),
            "a text chunk": (good, png(ihdr, (b"tEXt", b"Comment\x00made on my PC"), *image[1:])),
            "EXIF": (good, png(ihdr, (b"eXIf", b"MM\x00*"), *image[1:])),
            "data after the image": (good, png(*image, after=b"PK\x03\x04 hidden zip")),
            "a damaged chunk": (good, png(*image)[:-5] + b"\x00\x00\x00\x00\x00"),
            "too large": (good, png(ihdr, (b"IDAT", b"\x00" * (310 * 1024)), (b"IEND", b""))),
            "too many pixels": (good, png((b"IHDR", struct.pack(">IIBBBBB", 9000, 9000, 8, 3, 0, 0, 0)),
                                          *image[1:])),
            "not a PNG": (good, b"\xff\xd8\xff\xe0 a JPEG"),
        }
        for what, (path, data) in bad.items():
            with self.subTest(what):
                self.assertIn(path, paths(problems({path: data})))

    def test_own_files_list_must_match(self):
        found = problems({"files/Assets/Scripts/Compat/Extra.cs": b"class Extra {}\n"})
        self.assertIn("files/Assets/Scripts/Compat/Extra.cs", paths(found))
        found = problems(drop=["files/Assets/Scripts/Compat/Mine.cs"])
        self.assertIn("files/Assets/Scripts/Compat/Mine.cs", paths(found))

    def test_unreviewed_dependencies_are_refused(self):
        found = problems({"requirements.txt": b"pillow>=11.3\nsomething-new==1.0\n"})
        self.assertIn("requirements.txt", paths(found))
        found = problems({"requirements.txt": b"git+https://example.invalid/pkg.git\n"})
        self.assertIn("requirements.txt", paths(found))

    def test_release_archive_is_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "kit.zip")
            with zipfile.ZipFile(good, "w") as z:
                for name, data in GOOD.items():
                    z.writestr("indestructible-port-kit-v1/" + name, data)
            files, tree = from_archive(good)
            self.assertEqual(check(files, tree), [])
            bad = os.path.join(tmp, "bad.zip")
            with zipfile.ZipFile(bad, "w") as z:
                for name, data in GOOD.items():
                    z.writestr("indestructible-port-kit-v1/" + name, data)
                z.writestr("indestructible-port-kit-v1/files/Assets/Hull.png", b"\x89PNG\r\n")
            files, tree = from_archive(bad)
            self.assertIn("files/Assets/Hull.png", paths(check(files, tree)))


if __name__ == "__main__":
    unittest.main()
