#!/usr/bin/env python3
"""Check that the kit holds only what it may distribute: no game files, binaries, archives or secrets.

    python3 -I tools/check_repo.py                 # the files git tracks (or every file, outside git)
    python3 -I tools/check_repo.py --staged        # what the next commit would contain (pre-commit hook)
    python3 -I tools/check_repo.py --history       # every file in every commit
    python3 -I tools/check_repo.py --archive X.zip # a release archive
    python3 -I tools/check_repo.py --dependency-licenses   # licenses of the installed requirements

It needs no copy of the game, so it runs in CI. It can't tell whether a text file carries the game's
text: that needs your copy of the game and tools/check_recipes.py, run locally.

The rules are deliberately strict: the kit is text only, every file lives in a known place with a known
type, and nothing looks like an archive, a binary, an encoded blob, a Git LFS pointer or a key. A file
the rules don't expect is reported, so adding a new kind of file means changing this tool on purpose.
"""
import argparse
import fnmatch
import io
import json
import os
import re
import subprocess
import struct
import sys
import xml.etree.ElementTree as ElementTree
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from recipes_common import UnsafePath, safe_path  # noqa: E402

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Where each kind of file may live. A tracked file must match one of these patterns (fnmatch on the path
# relative to the kit, "/" separators; "*" also matches "/").
ALLOWED = (
    "README.md", "LICENSE", "LEGAL.md", "NOTICE.md", "THIRD_PARTY_NOTICES.md", "CONTRIBUTING.md", "SECURITY.md",
    "requirements.txt", ".gitignore", ".gitattributes", ".gitleaks.toml",
    ".github/CODEOWNERS", ".github/pull_request_template.md", ".github/ISSUE_TEMPLATE/*.md",
    ".github/ISSUE_TEMPLATE/*.yml", ".github/workflows/*.yml",
    ".githooks/pre-commit",
    "docs/*.md", "docs/media/*.svg", "docs/media/setup/*.png",
    "tools/*.py", "tests/*.py",
    "ios/*.sh", "ios/*.py", "ios/xcode-linux-template/*.plist", "ios/xcode-linux-template/*.yml",
    "ios/xcode-linux-template/*.xcprivacy",
    "unity/*.cs",
    "recipes/*.json",
    "files/Assets/*.cs", "files/Assets/*.meta", "files/Assets/*.json",
    "files/ProjectSettings/*.asset", "files/Packages/packages-lock.json",
    "data/*.json", "data/*.txt",
)

# Never in the kit, wherever they are and whatever the rules above say: the game, its parts, builds,
# archives and keys. Lower case; compared with the lower-cased file name.
FORBIDDEN_EXTENSIONS = {
    # apps, packages, executables, libraries
    ".ipa", ".apk", ".aab", ".obb", ".xapk", ".app", ".exe", ".dll", ".so", ".dylib", ".a", ".lib", ".o",
    ".pdb", ".mdb", ".jar", ".class", ".dex", ".wasm", ".bin", ".elf", ".nro", ".nso", ".nsp", ".xci",
    # Unity data and builds
    ".unity3d", ".assets", ".ress", ".resource", ".bundle", ".assetbundle", ".bytes", ".data", ".pck",
    # images, textures, models, sound, video, fonts
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tga", ".tif", ".tiff", ".psd", ".dds", ".ktx", ".ktx2", ".pvr",
    ".astc", ".webp", ".exr", ".hdr", ".ico", ".icns", ".svg", ".heic",
    ".fbx", ".obj", ".blend", ".dae", ".3ds", ".max", ".ma", ".mb", ".gltf", ".glb", ".stl",
    ".wav", ".mp3", ".ogg", ".aif", ".aiff", ".m4a", ".caf", ".flac", ".aac", ".wma", ".mid", ".midi",
    ".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv", ".ttf", ".otf", ".woff", ".woff2", ".fnt",
    # archives and disk images
    ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst", ".lz4", ".lzma", ".cab", ".dmg",
    ".iso", ".img", ".deb", ".rpm", ".pkg", ".appimage",
    # signing material and secrets
    ".p12", ".pfx", ".pem", ".key", ".cer", ".crt", ".der", ".mobileprovision", ".provisionprofile",
    ".keystore", ".jks", ".gpg", ".asc", ".sig", ".kdbx", ".env",
    # decompiler and database leftovers
    ".il", ".dump", ".sqlite", ".db",
}

# File names (lower case) that only come from the game, an export of it, a build or a secret store.
FORBIDDEN_NAMES = {
    "itunesartwork", "itunesmetadata.plist", "sc_info", "globalgamemanagers", "data.unity3d", "maindata",
    "unity default resources", "unity_builtin_extra", "global-metadata.dat", "il2cppdata", "metadata.json.br",
    "photon3unity3d.xml", "assembly-csharp.dll", "id_rsa", "id_ed25519", "credentials.json", ".netrc",
}
# Path parts that mean a game copy, an export, a Unity project or a build was added.
FORBIDDEN_DIRS = {
    "payload", "exportedproject", "auxiliaryfiles", "library", "temp", "logs", "obj", "usersettings",
    "build", "builds", "build-ios", "ios-icons", "streamingassets", "managed", "il2cpp_data", "xcode",
    "_codesignature", "__macosx",
}

MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_BASE64_RUN = 400
MAX_HEX_RUN = 256

MAGIC = (
    (b"PK\x03\x04", "a zip archive (ipa, apk, jar, zip)"), (b"PK\x05\x06", "an empty zip archive"),
    (b"7z\xbc\xaf\x27\x1c", "a 7z archive"), (b"Rar!", "a rar archive"), (b"\x1f\x8b", "gzip data"),
    (b"\xfd7zXZ", "xz data"), (b"BZh", "bzip2 data"), (b"\x28\xb5\x2f\xfd", "zstd data"),
    (b"\x89PNG", "a PNG image"), (b"\xff\xd8\xff", "a JPEG image"), (b"GIF8", "a GIF image"),
    (b"RIFF", "RIFF media (wav, avi, webp)"), (b"OggS", "Ogg audio"), (b"ID3", "MP3 audio"), (b"fLaC", "FLAC audio"),
    (b"MZ", "a Windows executable or DLL"), (b"\x7fELF", "an ELF executable"),
    (b"\xfe\xed\xfa\xce", "a Mach-O executable"), (b"\xfe\xed\xfa\xcf", "a Mach-O executable"),
    (b"\xce\xfa\xed\xfe", "a Mach-O executable"), (b"\xcf\xfa\xed\xfe", "a Mach-O executable"),
    (b"\xca\xfe\xba\xbe", "a fat Mach-O executable or Java class"), (b"UnityFS", "a Unity asset bundle"),
    (b"UnityWeb", "a Unity web bundle"), (b"UnityRaw", "a Unity raw bundle"), (b"SQLite format 3", "an SQLite database"),
    (b"%PDF", "a PDF file"), (b"bplist00", "a binary property list"), (b"dex\n", "Android bytecode"),
    (b"\x00asm", "WebAssembly"), (b"-----BEGIN", "a PEM key or certificate"),
)
LFS_POINTER = b"version https://git-lfs.github.com/spec/"
PRIVATE_KEY = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")
BASE64_RUN = re.compile(rb"[A-Za-z0-9+/]{%d,}={0,2}" % MAX_BASE64_RUN)
HEX_RUN = re.compile(rb"[0-9a-fA-F]{%d,}" % MAX_HEX_RUN)
DATA_URI = re.compile(rb"data:[a-z]+/[a-z0-9.+-]+;base64,", re.I)
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CODE_FILES = (".cs", ".shader")

# requirements.txt entries the project has reviewed, with the license their package declares, and the
# licenses the project accepts for tools it asks users to install.
KNOWN_DEPENDENCIES = {"pillow": "MIT-CMU"}
ACCEPTED_LICENSES = {"MIT", "MIT-CMU", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "PSF-2.0", "HPND"}


# The kit's own artwork: SVG drawings in docs/media/ (and, below, the setup assistant's screenshots). An SVG is
# checked as a self-contained drawing: no scripts, no pictures, no links or fonts from elsewhere.
ARTWORK = "docs/media/*.svg"
MAX_SVG_BYTES = 64 * 1024
SVG_NS = "{http://www.w3.org/2000/svg}"
SVG_ELEMENTS = {"svg", "title", "desc", "defs", "g", "rect", "circle", "ellipse", "line", "polyline",
                "polygon", "path", "text", "tspan", "linearGradient", "radialGradient", "stop", "pattern",
                "mask", "clipPath"}
LOCAL_REFERENCE = re.compile(r"^url\(#[A-Za-z][\w.-]*\)$")


def artwork_problems(data):
    if len(data) > MAX_SVG_BYTES:
        return ["SVG larger than %d KB" % (MAX_SVG_BYTES // 1024)]
    if re.search(rb"<!(DOCTYPE|ENTITY)", data, re.I) or b"<?xml-stylesheet" in data:
        return ["SVG with a DOCTYPE, entities or a style sheet"]
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        return ["SVG isn't well-formed XML (%s)" % error]
    problems = set()
    for element in root.iter():
        if not element.tag.startswith(SVG_NS) or element.tag[len(SVG_NS):] not in SVG_ELEMENTS:
            problems.add("SVG element the kit's artwork doesn't use (%s)" % element.tag.split("}")[-1])
        for name, value in element.attrib.items():
            local = name.split("}")[-1].lower()
            if local.startswith("on") or local in ("href", "style", "src") or name.startswith("{http://www.w3.org/1999/xlink}"):
                problems.add("SVG attribute the kit's artwork doesn't use (%s)" % local)
            elif "url(" in value and not LOCAL_REFERENCE.match(value.strip()):
                problems.add("SVG refers to something outside the drawing (%s)" % value)
            elif re.search(r"(https?|ftp|file|data|javascript):", value, re.I):
                problems.add("SVG attribute with an address (%s)" % local)
    return sorted(problems)


# Screenshots of the kit's own setup assistant (tools/setup_gui.py), which docs/SETUP_ASSISTANT.md shows.
# tools/setup_screenshots.py makes them with sample data; the maintainer adds them. Only these names,
# small, and PNG with nothing but image data: no text or other chunks, and nothing after the image.
SCREENSHOTS = "docs/media/setup/*.png"
SCREENSHOT_NAMES = {
    "linux-01-welcome.png", "linux-02-requirements.png", "linux-03-your-copy.png", "linux-04-project.png",
    "linux-05-build.png", "linux-05b-ios-notice.png", "linux-05c-ios-options.png", "linux-05d-building.png",
    "linux-06-done.png", "linux-07-android-building.png", "linux-08-android-done.png",
    "windows-01-welcome.png", "windows-02-requirements.png", "windows-03-your-copy.png",
    "windows-04-project.png", "windows-05-build.png", "windows-06-done.png", "windows-07-android-building.png",
    "windows-08-android-done.png",
}
MAX_SCREENSHOT_BYTES = 300 * 1024
MAX_SCREENSHOT_SIZE = (2400, 1600)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND"}


def is_screenshot(path):
    return fnmatch.fnmatchcase(path, SCREENSHOTS) and path.rsplit("/", 1)[-1] in SCREENSHOT_NAMES


def screenshot_problems(data):
    if len(data) > MAX_SCREENSHOT_BYTES:
        return ["screenshot larger than %d KB" % (MAX_SCREENSHOT_BYTES // 1024)]
    if not data.startswith(PNG_SIGNATURE):
        return ["screenshot isn't a PNG"]
    problems, at, seen = [], len(PNG_SIGNATURE), []
    while at < len(data):
        if at + 12 > len(data):
            return problems + ["screenshot ends inside a PNG chunk"]
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        if len(body) < length or at + 12 + length > len(data):
            return problems + ["screenshot ends inside a PNG chunk"]
        if zlib.crc32(kind + body) != struct.unpack(">I", data[at + 8 + length:at + 12 + length])[0]:
            problems.append("screenshot has a damaged PNG chunk (%s)" % kind.decode("latin-1"))
        if kind not in PNG_CHUNKS:
            problems.append("screenshot has a PNG chunk besides the image (%s): text, metadata or other data"
                            % kind.decode("latin-1"))
        if kind == b"IHDR" and length >= 8:
            width, height = struct.unpack(">II", body[:8])
            if width > MAX_SCREENSHOT_SIZE[0] or height > MAX_SCREENSHOT_SIZE[1]:
                problems.append("screenshot larger than %dx%d" % MAX_SCREENSHOT_SIZE)
        seen.append(kind)
        at += 12 + length
        if kind == b"IEND":
            break
    if not seen or seen[0] != b"IHDR" or seen[-1] != b"IEND":
        problems.append("screenshot isn't a complete PNG")
    if at < len(data):
        problems.append("data after the end of the screenshot")
    return problems


def allowed_place(path):
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in ALLOWED)


def name_problems(path):
    problems = []
    lower = path.lower()
    parts = lower.split("/")
    name = parts[-1]
    root, ext = os.path.splitext(name)
    # Every dotted part counts ("x.png.txt", "game.ipa.json"), except in a Unity .meta file, whose inner
    # extension only names the asset it describes ("IndestructibleAppIcon.jpg.meta" is text).
    exts = {ext} if ext == ".meta" else {ext} | {"." + p for p in name.split(".")[1:]}
    bad = sorted(e for e in exts if e in FORBIDDEN_EXTENSIONS
                 and not (e == ".svg" and exts == {".svg"} and fnmatch.fnmatchcase(path, ARTWORK))
                 and not (e == ".png" and exts == {".png"} and is_screenshot(path)))
    if bad:
        problems.append("file type that the kit never holds (%s)" % ", ".join(bad))
    if name in FORBIDDEN_NAMES or root in FORBIDDEN_NAMES:
        problems.append("file name that comes from the game, an export, a build or a key store")
    dirs = [p for p in parts[:-1] if p in FORBIDDEN_DIRS or p.endswith(".app") or p.endswith(".xcodeproj")]
    if dirs:
        problems.append("folder of a game copy, export, Unity project or build (%s)" % dirs[0])
    if not allowed_place(path):
        problems.append("not a place or type the kit expects (see ALLOWED in tools/check_repo.py)")
    return problems


def content_problems(path, data):
    problems = []
    if len(data) > MAX_FILE_BYTES:
        problems.append("larger than %d KB" % (MAX_FILE_BYTES // 1024))
    head = data[:16]
    for magic, what in MAGIC:
        if head.startswith(magic):
            if magic == b"-----BEGIN" and not PRIVATE_KEY.search(data[:200]) and b"CERTIFICATE" not in data[:200]:
                continue
            problems.append("content is %s" % what)
            break
    if data.startswith(LFS_POINTER):
        problems.append("Git LFS pointer: the kit doesn't use Git LFS")
    if b"\x00" in data:
        problems.append("binary content (NUL bytes)")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            problems.append("not UTF-8 text")
            text = None
        if text is not None:
            controls = sum(1 for c in text if ord(c) < 32 and c not in "\t\n\r")
            if controls:
                problems.append("control characters (%d)" % controls)
    if PRIVATE_KEY.search(data):
        problems.append("private key")
    if DATA_URI.search(data):
        problems.append("embedded data: URI")
    for pattern, what in ((BASE64_RUN, "base64-like"), (HEX_RUN, "hex")):
        for run in pattern.finditer(data):
            # A run of a few repeated characters can't hide anything (Unity writes its layer collision
            # matrix as "ffff...").
            if len(set(run.group())) > 4:
                problems.append("long %s run (%d chars) at byte %d" % (what, len(run.group()), run.start()))
                break
    if path == ".gitattributes" and re.search(rb"filter\s*=\s*lfs", data):
        problems.append("Git LFS filter: the kit doesn't use Git LFS")
    return problems


def recipe_problems(path, data):
    """A recipe must be the plain structure apply_recipes.py reads, about the file it is named after."""
    try:
        recipe = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        return ["recipe isn't valid JSON (%s)" % error]
    problems = []
    if not isinstance(recipe, dict) or set(recipe) != {"path", "base", "result", "ops"}:
        return ["recipe must have exactly path, base, result and ops"]
    target = recipe["path"]
    try:
        safe_path("/project", target)
    except UnsafePath as error:
        problems.append(str(error))
        return problems
    if path != "recipes/%s.json" % target:
        problems.append("recipe file name doesn't match its path (%s)" % target)
    for key in ("base", "result"):
        if not isinstance(recipe[key], str) or not HEX64.match(recipe[key]):
            problems.append("%s isn't a SHA-256" % key)
    if not isinstance(recipe["ops"], list):
        return problems + ["ops isn't a list"]
    for i, op in enumerate(recipe["ops"]):
        if not isinstance(op, dict) or set(op) != {"at", "del", "ins"} or not isinstance(op["ins"], list):
            problems.append("op %d isn't {at, del, ins}" % i)
            continue
        if not all(isinstance(op[k], int) and op[k] >= 0 for k in ("at", "del")):
            problems.append("op %d has a bad position" % i)
        for piece in op["ins"]:
            if isinstance(piece, str):
                continue
            if isinstance(piece, list) and len(piece) == 2 and all(isinstance(n, int) and n >= 0 for n in piece):
                continue
            if (isinstance(piece, list) and len(piece) == 3 and isinstance(piece[0], str)
                    and all(isinstance(n, int) and n >= 0 for n in piece[1:])):
                if not piece[0].endswith(CODE_FILES):
                    problems.append("op %d copies from %s; only code files may be copied from" % (i, piece[0]))
                try:
                    safe_path("/project", piece[0])
                except UnsafePath as error:
                    problems.append("op %d: %s" % (i, error))
                continue
            problems.append("op %d has a piece that is neither text nor a copy" % i)
    return problems


def own_files_problems(files):
    """files/ and data/own_files.txt must list the same files."""
    listed = files.get("data/own_files.txt")
    if listed is None:
        return []
    names = {line.strip() for line in listed.decode("utf-8", "replace").splitlines() if line.strip()}
    present = {p[len("files/"):] for p in files if p.startswith("files/")}
    problems = []
    for missing in sorted(names - present):
        problems.append(("files/" + missing, "listed in data/own_files.txt but not in files/"))
    for extra in sorted(present - names):
        problems.append(("files/" + extra, "in files/ but not listed in data/own_files.txt"))
    return problems


def requirement_problems(data):
    problems = []
    for line in data.decode("utf-8", "replace").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("-") or "://" in line or "@" in line:
            problems.append("only plain package requirements are allowed (%s)" % line)
            continue
        name = re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0].lower().replace("_", "-")
        if name not in KNOWN_DEPENDENCIES:
            problems.append("%s isn't a reviewed dependency (add it to KNOWN_DEPENDENCIES and "
                            "THIRD_PARTY_NOTICES.md after checking its license)" % name)
    return problems


def check(files, tree=None):
    """files: {path: bytes}. tree: [(mode, path)] from git, to catch submodules and links. Returns
    [(path, problem)]."""
    found = []
    total = 0
    for path in sorted(files):
        data = files[path]
        total += len(data)
        content = screenshot_problems(data) if is_screenshot(path) else content_problems(path, data)
        for problem in name_problems(path) + content:
            found.append((path, problem))
        if path.startswith("recipes/") and path.endswith(".json"):
            found.extend((path, p) for p in recipe_problems(path, data))
        if path == "requirements.txt":
            found.extend((path, p) for p in requirement_problems(data))
        if fnmatch.fnmatchcase(path, ARTWORK):
            found.extend((path, p) for p in artwork_problems(data))
        if path == ".gitmodules":
            found.append((path, "submodules: the kit has none"))
    found.extend(own_files_problems(files))
    for mode, path in tree or ():
        if mode == "160000":
            found.append((path, "submodule (gitlink): the kit has none"))
        elif mode == "120000":
            found.append((path, "symbolic link: the kit has none"))
    if total > MAX_TOTAL_BYTES:
        found.append(("(kit)", "more than %d MB in all" % (MAX_TOTAL_BYTES // 2 ** 20)))
    return found


def git(*args):
    return subprocess.run(["git", "-C", KIT] + list(args), check=True, capture_output=True).stdout


def tracked(staged):
    """{path: bytes} and [(mode, path)] for the index (staged) or the work tree."""
    tree = []
    files = {}
    for line in git("ls-files", "-s", "-z").split(b"\0"):
        if not line:
            continue
        info, path = line.split(b"\t", 1)
        mode, sha, _ = info.split()
        path = path.decode("utf-8", "surrogateescape")
        tree.append((mode.decode(), path))
        if mode in (b"160000", b"120000"):
            continue
        if staged:
            files[path] = git("cat-file", "blob", sha.decode())
        elif os.path.isfile(os.path.join(KIT, path)):
            with open(os.path.join(KIT, path), "rb") as f:
                files[path] = f.read()
    return files, tree


def history():
    """Every (commit, files, tree) reachable from any ref."""
    commits = git("rev-list", "--all").decode().split()
    for commit in commits:
        tree = []
        files = {}
        for line in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if not line:
                continue
            info, path = line.split(b"\t", 1)
            mode, kind, sha = info.split()
            path = path.decode("utf-8", "surrogateescape")
            tree.append((mode.decode(), path))
            if kind == b"blob" and mode != b"120000":
                files[path] = git("cat-file", "blob", sha.decode())
        yield commit, files, tree


def from_folder(root):
    files = {}
    for here, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            path = os.path.join(here, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if name.endswith(".pyc"):
                continue
            with open(path, "rb") as f:
                files[rel] = f.read()
    return files


def from_archive(path):
    """A release zip made with `git archive --prefix=<name>/`: its files, without that first folder."""
    files = {}
    tree = []
    with zipfile.ZipFile(path) as archive:
        names = [i for i in archive.infolist() if not i.is_dir()]
        prefixes = {i.filename.split("/", 1)[0] for i in names}
        strip = len(prefixes) == 1 and all("/" in i.filename for i in names)
        for info in names:
            rel = info.filename.split("/", 1)[1] if strip else info.filename
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                tree.append(("120000", rel))
                continue
            if info.file_size > MAX_FILE_BYTES * 4:
                files[rel] = b"\x00" * (MAX_FILE_BYTES + 1)  # reported as too large and binary, unread
                continue
            files[rel] = archive.read(info)
    return files, tree


def dependency_licenses():
    """For CI, after `pip install -r requirements.txt`: the license each installed requirement declares."""
    import importlib.metadata as metadata
    found = []
    for name, expected in sorted(KNOWN_DEPENDENCIES.items()):
        try:
            meta = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            found.append((name, "not installed"))
            continue
        declared = meta.get("License-Expression") or meta.get("License") or ""
        if declared.strip() != expected:
            found.append((name, "declares license %r, reviewed as %r" % (declared.strip()[:80], expected)))
        elif declared.strip() not in ACCEPTED_LICENSES:
            found.append((name, "license %s isn't in ACCEPTED_LICENSES" % declared))
        else:
            print("%s %s: %s" % (name, meta.get("Version"), declared))
    return found


def report(found, label):
    for path, problem in found:
        print("%s: %s: %s" % (label, path, problem) if label else "%s: %s" % (path, problem))
    return bool(found)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="check the git index (for a pre-commit hook)")
    mode.add_argument("--history", action="store_true", help="check every commit reachable from any ref")
    mode.add_argument("--archive", metavar="ZIP", nargs="+", help="check release archives")
    mode.add_argument("--dependency-licenses", action="store_true", help="check installed requirements' licenses")
    args = parser.parse_args()
    failed = False
    if args.dependency_licenses:
        failed = report(dependency_licenses(), "")
    elif args.archive:
        for path in args.archive:
            files, tree = from_archive(path)
            failed |= report(check(files, tree), os.path.basename(path))
            print("%s: %d files checked" % (os.path.basename(path), len(files)))
    elif args.history:
        seen = set()
        commits = 0
        for commit, files, tree in history():
            commits += 1
            found = [f for f in check(files, tree) if f not in seen]
            seen.update(found)
            failed |= report(found, commit[:7])
        print("%d commits checked" % commits)
    elif os.path.isdir(os.path.join(KIT, ".git")) or args.staged:
        files, tree = tracked(args.staged)
        failed = report(check(files, tree), "")
        print("%d files checked" % len(files))
    else:
        files = from_folder(KIT)
        failed = report(check(files), "")
        print("%d files checked" % len(files))
    if failed:
        sys.exit("Stopped: the kit may only hold its own text files (see above). If a rule is wrong, change "
                 "tools/check_repo.py in the same pull request and say why.")
    print("OK")


if __name__ == "__main__":
    main()
