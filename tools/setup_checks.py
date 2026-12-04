#!/usr/bin/env python3
"""What the setup assistant (tools/setup_gui.py) checks and runs, kept apart from its window so it can be
tested without one.

Nothing here installs, downloads or uploads anything. The assistant only checks what is on this computer
and runs the kit's own tools, with the same commands docs/BUILDING.md gives.
"""
import hashlib
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port  # noqa: E402  (constants only: port.main() runs only as a program)

TOOLS = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(TOOLS)
UNITY_VERSION = "6000.6.10f1"
PYTHON_MIN = (3, 9)
PILLOW_MIN = (11, 3)
STATE_VERSION = 1

# AssetRipper 2.0.0 (build 1ac666f): the SHA-256 GitHub shows for each file of the release.
ASSETRIPPER_VERSION = "2.0.0"
ASSETRIPPER_RELEASE = "https://github.com/AssetRipper/AssetRipper/releases/tag/2.0.0"
ASSETRIPPER_ARCHIVES = {
    "AssetRipper_linux_x64.tar.xz": "6f5d4352d36795b944243eb3ec790ec37dbca6d6756e52605bc8616e042d384e",
    "AssetRipper_linux_arm64.tar.xz": "8031752621d7fb27addab6108bad8bfbd43546bbb07b36912a987dfb4029c914",
    "AssetRipper_win_x64.zip": "9a7ef0e7c5c3ea5b90b4e6d855e2d98d5f7ec8c3f9e26fccbc194c6a7b01baf7",
    "AssetRipper_win_arm64.zip": "c2c3a335948aa0ecaf26baf22ac77e36993d1a1695b5db291cb63f66872627f1",
    "AssetRipper_mac_x64.tar.xz": "1b3836f135d16845cb57595fadff5739cbb86d28caaf621005b4301dba9b5a56",
    "AssetRipper_mac_arm64.tar.xz": "237a6da404bf089c5e5c71a5a9a698c2ea580872292dfa5ce21e25fd1dbe9045",
}

# The steps tools/port.py prints, in order, as "== <title>" lines (tests/test_setup_checks.py keeps this
# list in step with port.py).
PORT_STEPS = (
    "Checking the game copy",
    "Exporting with AssetRipper (a minute or two)",
    "Naming same-named assets as the port does",
    "Setting the port's GUIDs",
    "Fixing meshes",
    "Fixing ARGB4444 textures",
    "Copying lightmaps",
    "Renaming, copying and deleting files",
    "Applying the port's edits",
    "Taking out the legacy particle emitters",
    "Adding the port's own files",
    "Making the icons",
    "Converting the particle effects in Unity",
)

# Build targets, as in docs/BUILDING.md; how well each is tested, as in docs/COMPATIBILITY.md.
PLATFORMS = {
    "linux": dict(name="Linux", target="Linux64", method="BuildLinux.Build", arg="-linuxOutput",
                  output="Indestructible.x86_64", engine="LinuxStandaloneSupport", status="Tested",
                  note="Played start to finish, with local multiplayer."),
    "windows": dict(name="Windows", target="Win64", method="BuildDesktop.Windows", arg="-desktopOutput",
                    output="Indestructible.exe", engine="WindowsStandaloneSupport", status="Partly tested",
                    note="Run under Wine on Linux only so far."),
    "android": dict(name="Android", target="Android", method="BuildAndroid.Build", arg="-androidOutput",
                    output="Indestructible.apk", engine="AndroidPlayer", status="Partly tested",
                    note="Run in the Android emulator only."),
    "web": dict(name="Web", target="WebGL", method="BuildWeb.Build", arg="-webOutput",
                output="", engine="WebGLSupport", status="Experimental",
                note="Single player. Serve it on your own network only."),
    "macos": dict(name="macOS", target="OSXUniversal", method="BuildDesktop.Mac", arg="-desktopOutput",
                  output="Indestructible.app", engine="MacStandaloneSupport", status="Not verified",
                  note="Builds, but nobody has reported running it."),
}


class Check:
    """The result of one check: ok (True, False, or None when it can't be told), and text for people."""

    def __init__(self, ok, detail, fix="", how=""):
        # fix: a command or what to do; how: when fix is a command, what to know before running it.
        self.ok, self.detail, self.fix, self.how = ok, detail, fix, how

    def __repr__(self):
        return "Check(%r, %r, %r)" % (self.ok, self.detail, self.fix)


# ---------------------------------------------------------------- this computer

def host(platform=None):
    """'linux', 'windows', 'macos' or 'other'."""
    platform = platform or sys.platform
    if platform.startswith("linux"):
        return "linux"
    if platform in ("win32", "cygwin"):
        return "windows"
    if platform == "darwin":
        return "macos"
    return "other"


def config_dir(where=None, env=None):
    """Where the assistant keeps its state: never inside the project folder, which port.py wants empty."""
    where, env = where or host(), os.environ if env is None else env
    if where == "windows":
        base = env.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    elif where == "macos":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "indestructible-port-kit")


def load_state(folder):
    """The assistant's saved choices, or {} if there are none or they can't be read."""
    try:
        with open(os.path.join(folder, "setup-state.json"), encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict) or state.get("version") != STATE_VERSION:
        return {}
    return state


def save_state(folder, state):
    os.makedirs(folder, exist_ok=True)
    state = dict(state, version=STATE_VERSION)
    path = os.path.join(folder, "setup-state.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)


def check_python(version=None):
    version = tuple(version or sys.version_info[:3])
    text = ".".join(str(n) for n in version)
    if version[:2] < PYTHON_MIN:
        return Check(False, "%s; needs %d.%d or newer" % ((text,) + PYTHON_MIN), "Install a newer Python")
    return Check(True, "%s" % text)


def parse_version(text):
    numbers = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in numbers[:3])


def check_pillow(python=None, run=subprocess.run, where=None):
    """Pillow as the kit's tools will see it: the same Python, started with -I like they are."""
    python, where = python or sys.executable, where or host()
    try:
        result = run([python, "-I", "-c", "import PIL; print(PIL.__version__)"],
                     capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        result = None
    found = result.stdout.strip() if result is not None and result.returncode == 0 else ""
    fix = pillow_install_hint(where, python)
    windows = where == "windows"
    if not found and pillow_in_user_site(python, run):
        # pip puts it there when it can't write to Python's own folder (a Python installed for all users,
        # without an administrator terminal), and -I leaves that folder out.
        return Check(False, "Only in your user folder, which the kit's tools don't read", fix,
                     PILLOW_HOW["user-site-windows" if windows else "user-site"])
    if found and parse_version(found)[:2] >= PILLOW_MIN:
        return Check(True, "%s" % found)
    # Installing for a Python set up for all users needs an administrator terminal on Windows.
    how = PILLOW_HOW["administrator"] if windows and not python_folder_writable(python, run) else ""
    if not found:
        return Check(False, "Not installed; needed for the app icons", fix, how)
    return Check(False, "%s; needs %d.%d or newer" % ((found,) + PILLOW_MIN), fix, how)


def pillow_in_user_site(python=None, run=subprocess.run):
    """Whether Pillow sits in the user's own site-packages, which python -I doesn't read. Asked with -I
    too, so nothing from the current folder or the environment is loaded to find out."""
    code = ("import os, site; print(os.path.isfile(os.path.join(site.getusersitepackages(), 'PIL', "
            "'__init__.py')))")
    try:
        result = run([python or sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == "True"


def python_folder_writable(python=None, run=subprocess.run):
    """Whether pip, run as you, can install into this Python's own site-packages: by making (and at once
    removing) a temporary file there. Windows' permissions can't be read reliably any other way."""
    code = "import sysconfig, tempfile; tempfile.TemporaryFile(dir=sysconfig.get_paths()['purelib']).close()"
    try:
        result = run([python or sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return True  # can't tell: say nothing more than the command
    return result.returncode == 0


# What to know before running the command pillow_install_hint gives (Check.how), when it's more than
# "run this in a terminal".
PILLOW_HOW = {
    "administrator": "This Python is installed for all users, so installing into it needs a terminal "
                     "opened as administrator. Run this there, then press Check again.",
    "user-site-windows": "Pillow went to your user folder because this Python is installed for all users, "
                         "and the kit's tools don't read that folder. Run this in a terminal opened as "
                         "administrator, then press Check again. Or install Python just for you (the "
                         "installer's Install Now).",
    "user-site": "Pillow is in your user folder (pip install --user), which the kit's tools don't read. "
                 "Install it in a virtual environment, or your system's python3-pillow, then press Check "
                 "again.",
}


def pillow_install_hint(where=None, python=None):
    """pip with -I, like the kit's tools: it then neither counts nor falls back to a copy in your user
    folder, which they don't read."""
    where, python = where or host(), python or sys.executable
    if where == "windows":
        return '"%s" -I -m pip install "pillow>=11.3"' % python
    return '%s -I -m pip install "pillow>=11.3"  (in a virtual environment, or your system\'s python3-pillow)' % python


def free_bytes(path):
    """Free space where path is, or would be: the nearest folder that exists."""
    path = os.path.abspath(os.path.expanduser(path or "~"))
    while not os.path.isdir(path):
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


def check_space(path, need=15 * 1024 ** 3):
    free = free_bytes(path)
    if free is None:
        return Check(None, "Couldn't tell")
    text = "%d GB free" % (free // 1024 ** 3)
    if free < need:
        return Check(False, "%s; leave at least %d GB for the project and its builds" % (text, need // 1024 ** 3))
    return Check(True, text)


# ---------------------------------------------------------------- Unity

def unity_candidates(where=None, env=None):
    """Where Unity Hub installs Unity 6000.6.10f1, on each system."""
    where, env = where or host(), os.environ if env is None else env
    home = os.path.expanduser("~")
    if where == "windows":
        found = []
        for base in (env.get("ProgramFiles"), r"C:\Program Files"):
            if base:
                path = os.path.join(base, "Unity", "Hub", "Editor", UNITY_VERSION, "Editor", "Unity.exe")
                if path not in found:
                    found.append(path)
        return found
    if where == "macos":
        return ["/Applications/Unity/Hub/Editor/%s/Unity.app/Contents/MacOS/Unity" % UNITY_VERSION]
    return [os.path.join(home, "Unity", "Hub", "Editor", UNITY_VERSION, "Editor", "Unity")]


def find_unity(where=None, env=None):
    for path in unity_candidates(where, env):
        if os.path.isfile(path):
            return path
    return ""


def unity_root(unity, where=None):
    """The install folder (Unity Hub names it after the version): <root>/Editor/Unity or <root>/Unity.app."""
    where = where or host()
    if where == "macos":
        app = unity.split(".app" + os.sep)[0] + ".app" if (".app" + os.sep) in unity else unity
        return os.path.dirname(app)
    return os.path.dirname(os.path.dirname(unity))


def playback_engines(unity, where=None):
    where = where or host()
    if where == "macos":
        return os.path.join(unity_root(unity, where), "PlaybackEngines")
    return os.path.join(os.path.dirname(unity), "Data", "PlaybackEngines")


def unity_version(unity, run=subprocess.run, where=None):
    """The editor's version from `Unity -version`, or else from the folder Unity Hub installed it in."""
    try:
        result = run([unity, "-version"], capture_output=True, text=True, timeout=60)
        match = re.search(r"\b\d{4}\.\d+\.\d+[abfp]\d+\b", result.stdout or "")
        if match:
            return match.group(0)
    except (OSError, subprocess.TimeoutExpired):
        pass
    name = os.path.basename(unity_root(unity, where))
    return name if re.fullmatch(r"\d{4}\.\d+\.\d+[abfp]\d+", name) else ""


def check_unity(unity, run=subprocess.run, where=None):
    if not unity:
        return Check(False, "Not found", "Install Unity %s with Unity Hub, or choose its editor" % UNITY_VERSION)
    if not os.path.isfile(unity):
        return Check(False, "%s doesn't exist" % unity, "Choose the Unity editor program")
    version = unity_version(unity, run, where)
    if not version:
        return Check(None, "Couldn't tell its version; it must be %s" % UNITY_VERSION)
    if version != UNITY_VERSION:
        return Check(False, "This is Unity %s; the kit needs %s" % (version, UNITY_VERSION),
                     "Install Unity %s with Unity Hub" % UNITY_VERSION)
    return Check(True, unity)


def installed_modules(unity, where=None):
    """The build targets whose Unity module is installed, as keys of PLATFORMS (plus 'ios')."""
    engines = playback_engines(unity, where)
    try:
        names = {n.lower() for n in os.listdir(engines)}
    except OSError:
        return set()
    found = {key for key, p in PLATFORMS.items() if p["engine"].lower() in names}
    if "iossupport" in names:
        found.add("ios")
    return found


# ---------------------------------------------------------------- AssetRipper

def assetripper_name(where=None):
    return "AssetRipper.GUI.Free.exe" if (where or host()) == "windows" else "AssetRipper.GUI.Free"


def check_assetripper(path, where=None):
    where = where or host()
    name = assetripper_name(where)
    if not path:
        return Check(False, "Not chosen",
                     "Download AssetRipper %s, check the archive, unpack it and choose %s" % (ASSETRIPPER_VERSION, name))
    if os.path.isdir(path):
        inside = os.path.join(path, name)
        if os.path.isfile(inside):
            path = inside
        else:
            return Check(False, "%s isn't in this folder" % name, "Choose the %s program" % name)
    if not os.path.isfile(path):
        return Check(False, "%s doesn't exist" % path, "Choose the %s program" % name)
    if os.path.basename(path).lower() != name.lower():
        return Check(False, "This isn't %s" % name, "Choose the %s program from the unpacked folder" % name)
    if where != "windows" and not os.access(path, os.X_OK):
        return Check(False, "Can't be run: unpacking left it without permission to run", "make-executable")
    return Check(True, path)


def make_executable(path):
    """Let whoever may read the program also run it (what unpacking it should have done)."""
    mode = os.stat(path).st_mode
    os.chmod(path, mode | ((mode & 0o444) >> 2))


def sha256_file(path, chunk=1024 * 1024):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def check_archive(path):
    """Is this a release archive of AssetRipper 2.0.0? Compares its SHA-256 with the release's."""
    try:
        digest = sha256_file(path)
    except OSError as e:
        return Check(False, "Couldn't read it: %s" % e.strerror)
    for name, expected in ASSETRIPPER_ARCHIVES.items():
        if digest == expected:
            return Check(True, "%s from the AssetRipper %s release" % (name, ASSETRIPPER_VERSION))
    return Check(False, "Not an AssetRipper %s archive (SHA-256 %s…)" % (ASSETRIPPER_VERSION, digest[:16]),
                 "Download it again from the official release page")


# ---------------------------------------------------------------- the game copy and the project folder

class GameCopy(Check):
    def __init__(self, ok, detail, fix="", bundle="", version=""):
        Check.__init__(self, ok, detail, fix)
        self.bundle, self.version = bundle, version


def _info_from_ipa(path):
    with zipfile.ZipFile(path) as archive:
        plists = [n for n in archive.namelist()
                  if n.count("/") == 2 and n.startswith("Payload/") and n.endswith(".app/Info.plist")]
        if len(plists) != 1:
            return None
        return plistlib.loads(archive.read(plists[0]))


def _info_from_folder(folder):
    candidates = [folder] if folder.rstrip("/\\").endswith(".app") else []
    payload = os.path.join(folder, "Payload")
    if os.path.isdir(payload):
        candidates += [os.path.join(payload, n) for n in os.listdir(payload) if n.endswith(".app")]
    if len(candidates) != 1 or not os.path.isfile(os.path.join(candidates[0], "Info.plist")):
        return None
    with open(os.path.join(candidates[0], "Info.plist"), "rb") as f:
        return plistlib.load(f)


def check_game(path):
    """The same identity check port.py makes, without unpacking anything."""
    if not path:
        return GameCopy(False, "Not chosen", "Choose the .ipa file, or the folder it unpacks to")
    if not os.path.exists(path):
        return GameCopy(False, "%s doesn't exist" % path)
    try:
        info = _info_from_folder(path) if os.path.isdir(path) else _info_from_ipa(path)
    except (OSError, zipfile.BadZipFile, plistlib.InvalidFileException, ValueError):
        info = None
    if not isinstance(info, dict):
        return GameCopy(False, "Couldn't find the app in it",
                        "Choose the .ipa, or the folder it unpacks to (Payload/<name>.app or the .app itself)")
    bundle, version = info.get("CFBundleIdentifier", ""), info.get("CFBundleVersion", "")
    if bundle != port.BUNDLE_ID or version != port.VERSION:
        return GameCopy(False, "This is not Indestructible %s (found %s %s)" % (port.VERSION, bundle, version),
                        "The kit only works with version %s" % port.VERSION, bundle, version)
    return GameCopy(True, "Indestructible %s found" % port.VERSION, "", bundle, version)


def check_out(path, where=None, game=""):
    """A folder for the project: new or empty, as port.py wants, and not inside the kit or the copy."""
    where = where or host()
    if not path:
        return Check(False, "Not chosen", "Choose a new folder for the project")
    path = os.path.abspath(os.path.expanduser(path))
    for name, other in (("the kit", KIT), ("your copy of the game", game)):
        if other:
            other = os.path.abspath(other)
            if path == other or path.startswith(other.rstrip(os.sep) + os.sep):
                return Check(False, "This is inside %s" % name, "Choose a folder somewhere else")
    if os.path.isfile(path):
        return Check(False, "This is a file", "Choose a new folder")
    if os.path.isdir(path) and os.listdir(path):
        return Check(False, "This folder isn't empty", "Choose a new or empty folder")
    parent = path
    while not os.path.isdir(parent):
        parent = os.path.dirname(parent)
    if not os.access(parent, os.W_OK):
        return Check(False, "Can't write in %s" % parent, "Choose a folder you can write to")
    if where == "windows" and len(path) > 100:
        return Check(None, "Long path: Windows limits paths to 260 characters, and the project adds about 120",
                     "Choose a shorter path, such as C:\\indestructible-port")
    return Check(True, "New folder" if not os.path.exists(path) else "Empty folder")


# ---------------------------------------------------------------- resuming

# The assistant's screens, in order.
WELCOME, REQUIREMENTS, YOUR_COPY, MAKE_PROJECT, BUILD, DONE = range(6)

# What tools/port.py (and convert_particles.py, which it runs) write in the --out folder.
PORT_OUTPUTS = ("game", "assetripper", "assetripper.log", "ExportedProject", "particles.json", "ios-icons",
                "unity-particles.log")


def resume(state):
    """Where the assistant opens, from what it saved last time: (screen, reason). Only looks at files: the
    requirements are checked again once the window is up. The reason is empty when nothing needs saying."""
    if not state.get("agreed"):
        return WELCOME, ""
    unity, assetripper = state.get("unity", ""), state.get("assetripper", "")
    if not (state.get("requirements_ok") and unity and assetripper):
        return REQUIREMENTS, ""
    if not os.path.isfile(unity):
        return REQUIREMENTS, "Unity isn't at %s anymore." % unity
    if not os.path.exists(assetripper):
        return REQUIREMENTS, "AssetRipper isn't at %s anymore." % assetripper
    game, out = state.get("game", ""), state.get("out", "")
    if state.get("project_done") and out:
        if os.path.isdir(os.path.join(out, "ExportedProject", "Assets")):
            return BUILD, "back"
        return YOUR_COPY, "The project isn't in %s anymore. Make it again: choose your copy and a folder." % out
    if not (game and out):
        return YOUR_COPY, ""
    if not os.path.exists(game):
        return YOUR_COPY, "Your copy of the game isn't at %s anymore." % game
    if os.path.isdir(out) and os.listdir(out):
        return MAKE_PROJECT, "stopped"
    return MAKE_PROJECT, ""


def leftovers(out, made=PORT_OUTPUTS):
    """What is in the folder a tool made: (what the tool makes, anything else). By default the tool is
    port.py, in a run that didn't finish."""
    try:
        names = sorted(os.listdir(out))
    except OSError:
        return [], []
    return [n for n in names if n in made], [n for n in names if n not in made]


def empty_leftovers(out, made=PORT_OUTPUTS):
    """Deletes what the tool made in out, so it can run again there. Refuses when the folder has anything else:
    it may not be the folder the user thinks it is."""
    ours, others = leftovers(out, made)
    if others:
        raise OSError("%s has other files too: %s" % (out, ", ".join(others[:5])))

    def writable(function, path, _):  # Windows won't delete read-only files
        os.chmod(path, 0o700)
        function(path)

    for name in ours:
        path = os.path.join(out, name)
        if os.path.isdir(path) and not os.path.islink(path):
            if sys.version_info >= (3, 12):
                shutil.rmtree(path, onexc=writable)
            else:
                shutil.rmtree(path, onerror=writable)
        else:
            os.remove(path)


# ---------------------------------------------------------------- commands

def port_command(game, assetripper, out, unity, python=None):
    """tools/port.py, as docs/BUILDING.md runs it."""
    return [python or sys.executable, "-I", os.path.join(TOOLS, "port.py"), "--game", game,
            "--assetripper", assetripper, "--unity", unity, "--out", out]


def build_output(builds, key):
    """Where a platform's build goes: <builds>/<platform>/<program>, or the folder for the web build."""
    platform = PLATFORMS[key]
    folder = os.path.join(builds, key)
    return os.path.join(folder, platform["output"]) if platform["output"] else folder


def build_command(unity, project, key, builds, log):
    platform = PLATFORMS[key]
    return [unity, "-batchmode", "-quit", "-projectPath", project, "-buildTarget", platform["target"],
            "-executeMethod", platform["method"], platform["arg"], build_output(builds, key), "-logFile", log]


LOGS_KEPT = 5  # of each kind (port, each platform, ios, ios-install): the newest ones


def new_log(folder, name, keep=LOGS_KEPT, now=None):
    """The path for a new log, <folder>/<name>-<date>-<time>.log: trying again doesn't overwrite the log of
    the try that failed. Of the older logs of that name, all but the newest keep - 1 are deleted."""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    pattern = re.compile(re.escape(name) + r"-\d{8}-\d{6}(-\d+)?\.log")
    try:
        old = sorted((f for f in os.listdir(folder) if pattern.fullmatch(f)),
                     key=lambda f: os.path.getmtime(os.path.join(folder, f)))
    except OSError:
        old = []
    for f in old[:max(0, len(old) - (keep - 1))]:
        try:
            os.remove(os.path.join(folder, f))
        except OSError:
            pass
    path, n = os.path.join(folder, "%s-%s.log" % (name, stamp)), 1
    while os.path.exists(path):  # two in the same second
        n += 1
        path = os.path.join(folder, "%s-%s-%d.log" % (name, stamp, n))
    return path


def note_in_log(path, text):
    """Adds a line of the assistant's own to a log, such as why a tool couldn't even start."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("[setup assistant] %s\n" % text)
    except OSError:
        pass


def quote(argument):
    """An argument as it would be typed in a shell, for the "Show command" view only (never executed)."""
    if argument and re.fullmatch(r"[\w@%+=:,./\\-]+", argument):
        return argument
    return '"%s"' % argument.replace('"', '\\"')


def command_text(command):
    return " ".join(quote(a) for a in command)


def step_of(line):
    """The index in PORT_STEPS of a "== <title>" line from port.py, or None."""
    if not line.startswith("== "):
        return None
    title = line[3:].strip()
    return PORT_STEPS.index(title) if title in PORT_STEPS else None


def default_targets(where=None):
    """The build that is checked to begin with: this computer's own platform."""
    mine = {"linux": "linux", "windows": "windows", "macos": "macos"}.get(where or host())
    return [mine] if mine else []


def ios_available(where=None):
    """iOS builds go through ios/build_ios.sh and xtool, which run on Linux (not on Windows)."""
    return (where or host()) == "linux"


# ---------------------------------------------------------------- iOS (advanced, Linux only)
#
# The assistant only wraps ios/build_ios.sh. It never asks for the Apple account (xtool keeps the session
# that 'xtool auth login' made), and never downloads or installs the SDK ('xtool setup' does, if the user
# runs it).

XTOOL_VERSION = "2.0.0-beta.2"
XTOOL_SHA256 = "512fce299d48b0c59e7bd32787a07ecd018d61a529ed17757b9019d709a667fd"  # docs/BUILDING.md
XTOOL_RELEASES = "https://github.com/xtool-org/xtool/releases"
IOS_STEPS = ("Unity export", "il2cpp", "Xcode project for xtool", "xtool build", "Install over USB")
# What ios/build_ios.sh writes in its --out folder.
IOS_OUTPUTS = ("Xcode", "Native", "Xcode-Linux", "toolchain", "unity-export.log", "il2cpp-build.log",
               "il2cpp-cache-release", "il2cpp-cache-debug", "xtool-build.log")
IOS_SCRIPT = os.path.join(KIT, "ios", "build_ios.sh")


def ios_sdk(home=None):
    """Where 'xtool setup' puts the iOS SDK (build_ios.sh's default)."""
    return os.path.join(home or os.path.expanduser("~"), ".config", "xtool", "darwin.xtoolsdk", "Xcode.app",
                        "Contents", "Developer", "Platforms", "iPhoneOS.platform", "Developer", "SDKs",
                        "iPhoneOS.sdk")


def check_ios_sdk(path=None):
    path = path or ios_sdk()
    if os.path.isdir(path):
        return Check(True, "From xtool setup")
    return Check(False, "Not found", "Run xtool setup once, in a terminal: it installs the SDK")


def check_bundle_id(text):
    """An identifier of the user's own: xtool signs the app under it."""
    if not text:
        return Check(False, "Not set", "Give an identifier of your own, such as com.yourname.indestructible")
    if not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", text):
        return Check(False, "Letters, digits and hyphens, in parts joined by dots",
                     "For example com.yourname.indestructible")
    if text.lower() == port.BUNDLE_ID.lower():
        return Check(False, "That is the original game's identifier", "Use one of your own")
    return Check(True, text)


def check_xtool_beta(path):
    """The xtool 2.0 beta AppImage, checked against the SHA-256 in docs/BUILDING.md (it builds the .ipa)."""
    if not path:
        return Check(False, "Not chosen", "Choose the xtool %s AppImage you downloaded" % XTOOL_VERSION)
    if not os.path.isfile(path):
        return Check(False, "%s doesn't exist" % path, "Choose the AppImage")
    if sha256_file(path) != XTOOL_SHA256:
        return Check(False, "Its SHA-256 isn't the one in BUILDING.md: not xtool %s, or a damaged download"
                     % XTOOL_VERSION, "Download it again from xtool's release page")
    if not os.access(path, os.X_OK):
        return Check(False, "SHA-256 matches, but it isn't runnable", "make-executable")
    return Check(True, "SHA-256 matches the one in BUILDING.md")


def find_xtool(which=shutil.which):
    """The xtool that installs and lists devices: the one on PATH, as build_ios.sh uses."""
    return which("xtool") or ""


def find_clang_dir(which=shutil.which):
    clang = which("clang")
    return os.path.dirname(clang) if clang else ""


def check_clang(folder, run=subprocess.run):
    """clang and llvm-ar able to build for the iPhone (build_ios.sh's --clang-dir)."""
    if not folder:
        return Check(False, "No clang on your PATH", "Choose the folder with clang and llvm-ar, such as a "
                     "Swift toolchain's usr/bin")
    missing = [t for t in ("clang", "llvm-ar") if not os.access(os.path.join(folder, t), os.X_OK)]
    if missing:
        return Check(False, "%s not found in %s" % (" and ".join(missing), folder), "Choose another folder")
    try:
        targets = run([os.path.join(folder, "clang"), "-print-targets"], capture_output=True, text=True,
                      timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return Check(None, "Couldn't run clang to see what it builds for")
    if "aarch64" not in targets and "arm64" not in targets:
        return Check(False, "This clang can't build for arm64, the iPhone's processor",
                     "Use a Swift toolchain's clang")
    return Check(True, "clang and llvm-ar found; builds for arm64")


def xtool_env():
    return dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1")


def check_iphone(xtool, run=subprocess.run):
    """An iPhone connected over USB, as xtool sees it. Only says whether there is one: not its name."""
    if not xtool:
        return Check(False, "xtool isn't on your PATH", "Install xtool: it installs the app on the iPhone")
    try:
        result = run([xtool, "devices", "--usb", "--no-wait"], capture_output=True, text=True, timeout=30,
                     env=xtool_env())
    except (OSError, subprocess.SubprocessError):
        return Check(None, "Couldn't ask xtool")
    found = [line for line in result.stdout.splitlines() if "[usb]" in line]
    if result.returncode != 0:
        return Check(None, "xtool couldn't list devices")
    if not found:
        return Check(False, "No iPhone connected over USB", "Connect it with a cable, unlock it and tap Trust. "
                     "The usbmuxd service must be installed")
    return Check(True, "Connected over USB" if len(found) == 1 else "%d connected over USB: keep one" % len(found))


def check_xtool_session(xtool, run=subprocess.run):
    """Whether xtool has an Apple session. Reads only the first line: the account itself is never shown,
    kept or logged here."""
    if not xtool:
        return Check(False, "xtool isn't on your PATH", "Install xtool, then sign in with it")
    try:
        result = run([xtool, "auth", "status"], capture_output=True, text=True, timeout=30, env=xtool_env())
    except (OSError, subprocess.SubprocessError):
        return Check(None, "Couldn't ask xtool")
    first = (result.stdout.strip().splitlines() or [""])[0]
    if result.returncode == 0 and first.startswith("Logged in"):
        return Check(True, "Signed in, in xtool. This setup never sees your account")
    return Check(False, "Not signed in", "Sign in once, in a terminal: xtool auth login")


def ios_out(builds):
    return os.path.join(builds, "ios")


def ios_ipa(out):
    return os.path.join(out, "Xcode-Linux", "xtool", "Indestructible.ipa")


def ios_command(unity, xtool_beta, xtool, project, icons, out, bundle_id, clang_dir, install):
    """ios/build_ios.sh, as docs/BUILDING.md runs it (env sets the variables it reads)."""
    command = ["env", "UNITY=" + unity, "XTOOL_BETA=" + xtool_beta]
    if xtool:
        command.append("XTOOL=" + xtool)
    command += ["APPIMAGE_EXTRACT_AND_RUN=1", "bash", IOS_SCRIPT, "--project", project, "--icons", icons,
                "--out", out, "--bundle-id", bundle_id, "--clang-dir", clang_dir]
    return command + (["--install"] if install else [])


def install_command(xtool, ipa):
    """Installs a made .ipa on the iPhone connected over USB (what build_ios.sh --install runs)."""
    return [xtool, "install", "--usb", ipa]


def install_problem(line):
    """What a line of xtool's output says went wrong when installing, in the user's terms, or ""."""
    if "maximum number of installed apps" in line:
        return ("This iPhone already has 3 apps installed with a free Apple account, the most it allows. Delete "
                "one of them from the iPhone (copy its saves out first), then install again.")
    if "DeviceLocked" in line or "device is locked" in line.lower():
        return "The iPhone was locked. Unlock it, then install again."
    if "No devices" in line or "No device found" in line:
        return "xtool didn't find the iPhone. Connect it with a cable, unlock it and tap Trust."
    return ""


def ios_step_of(line):
    """The step build_ios.sh starts on this line of its output ("== 2/5 il2cpp ..."), or None."""
    m = re.match(r"== ([1-5])/5 ", line)
    return int(m.group(1)) - 1 if m else None


# ---------------------------------------------------------------- running and stopping tools

def popen_options(where=None):
    """Start a tool in its own process group, so Cancel can stop it together with what it started."""
    if (where or host()) == "windows":
        # Its own group, and no console window of its own when the assistant was opened by double-click.
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
                | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {"start_new_session": True}


def stop(process, where=None, run=subprocess.run):
    """Stop a tool and everything it started (AssetRipper, Unity)."""
    if process.poll() is not None:
        return
    if (where or host()) == "windows":
        run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    try:
        process.wait(15)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
