#!/usr/bin/env python3
"""Make the Unity 6 project of the port from your own copy of Indestructible 3.0.1 for iOS.

    python3 -I tools/port.py --game <Indestructible.ipa or its unpacked folder>
                             --assetripper <path to AssetRipper.GUI.Free (AssetRipper 2.0.0)>
                             --out <new folder>
                             [--unity <path to the Unity 6000.6.10f1 editor>]

Writes <out>/ExportedProject, the Unity project, and <out>/ios-icons. Every step checks its input, so an
export that isn't the expected one stops the run with a message instead of giving a broken project.
Without --unity the last step (converting the particle effects, which needs the Unity editor) is printed
for you to run.

The game's executable is not needed and is left out: everything comes from the app's Data folder.
"""
import argparse
import http.client
import os
import plistlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import zipfile

TOOLS = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(TOOLS)
BUNDLE_ID = "com.glu.indesttm"
VERSION = "3.0.1"
# AssetRipper settings the recipes were made with: its defaults, plus static mesh separation.
ASSETRIPPER_SETTINGS = {
    "EnableStaticMeshSeparation": "true", "PreferOriginalTextureExtension": "true",
    "DefaultVersion": "0.0.0a0", "TargetVersion": "0.0.0a0", "BundledAssetsExportMode": "DirectExport",
    "ScriptContentLevel": "Level2", "AudioExportFormat": "Default", "ImageExportFormat": "Png",
    "LightmapTextureExportFormat": "Yaml", "SpriteExportMode": "Yaml", "ShaderExportMode": "Dummy",
    "TextExportMode": "Parse", "ScriptLanguageVersion": "AutoSafe", "ScriptExportMode": "Hybrid",
}


def step(title):
    print("\n== " + title, flush=True)


# The app unpacks to under 300 MB. Anything far bigger isn't the game (or is a zip bomb): refuse it
# before writing anything.
MAX_APP_BYTES = 2 * 1024 ** 3


def check_info(info):
    if info.get("CFBundleIdentifier") != BUNDLE_ID or info.get("CFBundleVersion") != VERSION:
        sys.exit("This is not Indestructible %s (found %s %s)."
                 % (VERSION, info.get("CFBundleIdentifier"), info.get("CFBundleVersion")))
    return info["CFBundleExecutable"]


def stage_from_ipa(ipa, stage):
    """Unpack the app from the IPA without its executable; returns (app folder, artwork path or None)."""
    with zipfile.ZipFile(ipa) as archive:
        names = archive.namelist()
        plists = [n for n in names if n.count("/") == 2 and n.startswith("Payload/") and n.endswith(".app/Info.plist")]
        if len(plists) != 1:
            sys.exit("Couldn't find the app inside %s." % ipa)
        app = plists[0][:-len("Info.plist")]
        executable = app + check_info(plistlib.loads(archive.read(plists[0])))
        target = os.path.realpath(stage)
        # zipfile never writes more than the size an entry declares, so this bounds what is written.
        total = sum(i.file_size for i in archive.infolist() if i.filename.startswith(app) and i.filename != executable)
        if total > MAX_APP_BYTES:
            sys.exit("The app in %s unpacks to %d MB, far more than the game; is it the right file?" % (ipa, total // 2 ** 20))
        for name in names:
            if not name.startswith(app) or name == executable or name.endswith("/"):
                continue
            path = os.path.realpath(os.path.join(target, name))
            if not path.startswith(target + os.sep):
                sys.exit("Unexpected path in the IPA: %s" % name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with archive.open(name) as source, open(path, "wb") as out:
                shutil.copyfileobj(source, out)
        artwork = None
        if "iTunesArtwork" in names:
            artwork = os.path.join(stage, "iTunesArtwork")
            with archive.open("iTunesArtwork") as source, open(artwork, "wb") as out:
                shutil.copyfileobj(source, out)
    return os.path.join(stage, app), artwork


def stage_from_folder(folder, stage):
    """Copy the app from an unpacked IPA (or an .app folder) without its executable."""
    candidates = [folder] if folder.rstrip("/").endswith(".app") else []
    payload = os.path.join(folder, "Payload")
    if os.path.isdir(payload):
        candidates += [os.path.join(payload, n) for n in os.listdir(payload) if n.endswith(".app")]
    if len(candidates) != 1 or not os.path.isfile(os.path.join(candidates[0], "Info.plist")):
        sys.exit("Couldn't find the app in %s (expected Payload/<name>.app or an .app folder)." % folder)
    source = candidates[0]
    with open(os.path.join(source, "Info.plist"), "rb") as f:
        executable = check_info(plistlib.load(f))
    # The app has no links; following one could copy (and export) files from elsewhere on the computer.
    total = 0
    for here, dirs, files in os.walk(source):
        for name in dirs + files:
            path = os.path.join(here, name)
            if os.path.islink(path):
                sys.exit("%s is a link; the game's app has none. Unpack the IPA again." % path)
            if name in files:
                total += os.path.getsize(path)
    if total > MAX_APP_BYTES:
        sys.exit("%s holds %d MB, far more than the game; is it the right folder?" % (source, total // 2 ** 20))
    app = os.path.join(stage, os.path.basename(source.rstrip("/")))
    shutil.copytree(source, app, ignore=lambda d, names: [executable] if d == source else [])
    artwork = os.path.join(folder, "iTunesArtwork")
    return app, artwork if os.path.isfile(artwork) else None


def png_width(path):
    """Width from a PNG's IHDR, which Apple's iOS PNGs put after an extra CgBI chunk; 0 if not a PNG."""
    with open(path, "rb") as f:
        head = f.read(64)
    at = head.find(b"IHDR")
    if not head.startswith(b"\x89PNG\r\n\x1a\n") or at < 0 or len(head) < at + 8:
        return 0
    return int.from_bytes(head[at + 4:at + 8], "big")


def fallback_artwork(app):
    """The largest Icon*.png of the app, for copies that come without iTunesArtwork."""
    best, size = None, 0
    for name in sorted(os.listdir(app)):
        if name.lower().startswith("icon") and name.endswith(".png"):
            width = png_width(os.path.join(app, name))
            if width > size:
                best, size = os.path.join(app, name), width
    return best


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def post(port, path, fields, timeout):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    connection.request("POST", path, urllib.parse.urlencode(fields),
                       {"Content-Type": "application/x-www-form-urlencoded"})
    response = connection.getresponse()
    response.read()
    connection.close()
    if response.status >= 400:
        sys.exit("AssetRipper refused %s (HTTP %d)." % (path, response.status))


def export(assetripper, app, out, log):
    port = free_port()
    server = subprocess.Popen([os.path.abspath(assetripper), "--headless", "--port", str(port), "--log-path", log],
                              cwd=os.path.dirname(os.path.abspath(assetripper)),
                              stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if server.poll() is not None:
                    sys.exit("AssetRipper stopped while starting; see %s" % log)
                time.sleep(1)
        else:
            sys.exit("AssetRipper didn't start; see %s" % log)
        post(port, "/Settings/Update", ASSETRIPPER_SETTINGS, 60)
        post(port, "/LoadFolder", {"Path": os.path.abspath(app)}, 1800)
        post(port, "/Export/UnityProject", {"Path": os.path.abspath(out)}, 3600)
    finally:
        server.terminate()
        try:
            server.wait(30)
        except subprocess.TimeoutExpired:
            server.kill()
    if not os.path.isdir(os.path.join(out, "ExportedProject", "Assets")):
        sys.exit("AssetRipper didn't write a project; see %s" % log)
    return os.path.join(out, "ExportedProject")


def tool(name, *args):
    sys.stdout.flush()  # keep our lines before the tool's when the output goes to a file
    result = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, name)] + list(args))
    if result.returncode != 0:
        sys.exit("Stopped: %s failed." % name)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game", required=True, help="Indestructible 3.0.1 .ipa, or the folder it unpacks to")
    parser.add_argument("--assetripper", required=True, help="AssetRipper 2.0.0 executable (AssetRipper.GUI.Free)")
    parser.add_argument("--out", required=True, help="new folder for the project")
    parser.add_argument("--unity", help="Unity 6000.6.10f1 editor executable, for the last step")
    args = parser.parse_args()
    # AssetRipper and Unity run from other folders, so every path is made absolute first.
    for name in ("game", "assetripper", "out", "unity"):
        if getattr(args, name):
            setattr(args, name, os.path.abspath(os.path.expanduser(getattr(args, name))))
    if os.path.exists(args.out) and os.listdir(args.out):
        sys.exit("%s isn't empty; give a new folder." % args.out)
    os.makedirs(args.out, exist_ok=True)
    stage = os.path.join(args.out, "game")
    project = os.path.join(args.out, "ExportedProject")
    particles = os.path.join(args.out, "particles.json")

    step("Checking the game copy")
    if os.path.isdir(args.game):
        app, artwork = stage_from_folder(args.game, stage)
    else:
        app, artwork = stage_from_ipa(args.game, stage)
    print("Indestructible %s found." % VERSION)

    step("Exporting with AssetRipper (a minute or two)")
    # AssetRipper empties the folder it exports to, so it gets one of its own.
    exported = export(args.assetripper, app, os.path.join(args.out, "assetripper"),
                      os.path.join(args.out, "assetripper.log"))
    os.rename(exported, project)
    shutil.rmtree(os.path.join(args.out, "assetripper"))

    step("Naming same-named assets as the port does")
    tool("canonical_names.py", "apply", project)
    step("Setting the port's GUIDs")
    tool("normalize_guids.py", project)
    step("Fixing meshes")
    tool("fix_meshes.py", project)
    step("Fixing ARGB4444 textures")
    tool("fix_argb4444.py", project)
    step("Copying lightmaps")
    tool("copy_lightmaps.py", project)
    step("Renaming, copying and deleting files")
    tool("move_files.py", project)
    step("Applying the port's edits")
    tool("apply_recipes.py", os.path.join(KIT, "recipes"), project)
    step("Taking out the legacy particle emitters")
    tool("extract_particles.py", project, particles)
    step("Adding the port's own files")
    tool("own_files.py", "install", project)
    step("Making the icons")
    if not artwork:
        artwork = fallback_artwork(app)
        print("No iTunesArtwork in this copy; using %s" % os.path.basename(artwork))
    tool("make_icons.py", artwork, project, os.path.join(args.out, "ios-icons"))
    shutil.rmtree(stage)

    step("Converting the particle effects in Unity")
    if args.unity:
        tool("convert_particles.py", "--unity", args.unity, "--project", project, "--particles", particles)
        print("\nDone. Open %s with Unity 6000.6.10f1." % project)
    else:
        print("Run this once, with Unity closed (the first run imports the whole project, which takes a while):\n"
              "  python3 -I %s --unity <Unity editor> --project %s --particles %s"
              % (os.path.join(TOOLS, "convert_particles.py"), project, particles))


if __name__ == "__main__":
    main()
