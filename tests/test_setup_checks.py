"""Tests for tools/setup_checks.py with made-up files: no game, Unity or AssetRipper needed.

    python3 -I -m unittest discover -s tests
"""
import hashlib
import os
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import setup_checks as sc  # noqa: E402

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INFO = {"CFBundleIdentifier": "com.glu.indesttm", "CFBundleVersion": "3.0.1", "CFBundleExecutable": "Game"}


def ran(stdout="", code=0):
    """A stand-in for subprocess.run that returns the given output."""
    def run(*args, **kwargs):
        return subprocess.CompletedProcess(args, code, stdout, "")
    return run


class InStepWithTheKit(unittest.TestCase):
    """The assistant repeats a few facts from port.py and the docs; these fail if they drift apart."""

    def test_port_steps_are_the_ones_port_py_prints(self):
        with open(os.path.join(KIT, "tools", "port.py"), encoding="utf-8") as f:
            printed = re.findall(r'^\s*step\("([^"]+)"\)', f.read(), re.M)
        self.assertEqual(tuple(printed), sc.PORT_STEPS)

    def test_platforms_match_the_build_table(self):
        with open(os.path.join(KIT, "docs", "BUILDING.md"), encoding="utf-8") as f:
            table = f.read()
        for key, p in sc.PLATFORMS.items():
            row = "| `%s` | `%s` | `%s " % (p["target"], p["method"], p["arg"])
            self.assertIn(row, table, key)

    def test_port_outputs_are_what_port_py_writes(self):
        with open(os.path.join(KIT, "tools", "port.py"), encoding="utf-8") as f:
            written = set(re.findall(r'os\.path\.join\((?:args\.)?out, "([^"]+)"', f.read()))
        with open(os.path.join(KIT, "tools", "convert_particles.py"), encoding="utf-8") as f:
            written |= set(re.findall(r'"([\w-]+\.log)"', f.read()))
        self.assertEqual(written, set(sc.PORT_OUTPUTS))

    def test_linux_archive_hash_matches_the_docs(self):
        with open(os.path.join(KIT, "docs", "BUILDING.md"), encoding="utf-8") as f:
            docs = f.read()
        self.assertIn(sc.ASSETRIPPER_ARCHIVES["AssetRipper_linux_x64.tar.xz"], docs)


class ThisComputer(unittest.TestCase):
    def test_host(self):
        self.assertEqual(sc.host("linux"), "linux")
        self.assertEqual(sc.host("win32"), "windows")
        self.assertEqual(sc.host("darwin"), "macos")
        self.assertEqual(sc.host("sunos5"), "other")

    def test_config_dir_is_per_system(self):
        self.assertEqual(sc.config_dir("linux", {"XDG_CONFIG_HOME": "/c"}), os.path.join("/c", "indestructible-port-kit"))
        self.assertEqual(sc.config_dir("windows", {"APPDATA": "/a"}), os.path.join("/a", "indestructible-port-kit"))

    def test_state_round_trip_and_bad_state(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(sc.load_state(d), {})
            sc.save_state(d, {"game": "/g.ipa"})
            self.assertEqual(sc.load_state(d)["game"], "/g.ipa")
            with open(os.path.join(d, "setup-state.json"), "w") as f:
                f.write("[1, 2")
            self.assertEqual(sc.load_state(d), {})
            with open(os.path.join(d, "setup-state.json"), "w") as f:
                f.write('{"version": 99}')
            self.assertEqual(sc.load_state(d), {})

    def test_python_and_pillow(self):
        self.assertTrue(sc.check_python((3, 12, 1)).ok)
        self.assertFalse(sc.check_python((3, 8, 10)).ok)
        self.assertTrue(sc.check_pillow("py", ran("11.3.0\n")).ok)
        self.assertFalse(sc.check_pillow("py", ran("10.4.0\n")).ok)
        self.assertFalse(sc.check_pillow("py", ran("", 1)).ok)

    def test_pillow_only_in_the_user_folder(self):
        def run(command, **kwargs):  # -I can't import it; it's in site.getusersitepackages()
            found = "getusersitepackages" in command[-1]
            return subprocess.CompletedProcess(command, 0 if found else 1, "True\n" if found else "", "")
        for where, how in (("windows", "user-site-windows"), ("linux", "user-site")):
            check = sc.check_pillow("py", run, where)
            self.assertFalse(check.ok)
            self.assertIn("user folder", check.detail)
            self.assertIn("-I -m pip install", check.fix)  # -I: pip won't count or reuse that copy
            self.assertEqual(check.how, sc.PILLOW_HOW[how])

    def test_pillow_for_a_python_installed_for_all_users(self):
        def python(writable):
            def run(command, **kwargs):
                code = command[-1]
                ok = writable if "TemporaryFile" in code else False
                out = "False\n" if "getusersitepackages" in code else ""
                return subprocess.CompletedProcess(command, 0 if ok or out else 1, out, "")
            return run
        self.assertEqual(sc.check_pillow("py", python(False), "windows").how, sc.PILLOW_HOW["administrator"])
        self.assertEqual(sc.check_pillow("py", python(True), "windows").how, "")
        self.assertEqual(sc.check_pillow("py", python(False), "linux").how, "")  # the hint says venv there
        def cant_run(command, **kwargs):
            raise OSError("no such program")
        self.assertEqual(sc.check_pillow("py", cant_run, "windows").how, "")  # can't tell: plain command
        old = sc.check_pillow("py", lambda c, **k: subprocess.CompletedProcess(
            c, 0 if "PIL" in c[-1] and "site" not in c[-1] else 1, "10.4.0\n", ""), "windows")
        self.assertFalse(old.ok)
        self.assertEqual(old.how, sc.PILLOW_HOW["administrator"])  # upgrading needs it too

    def test_space(self):
        self.assertIsNotNone(sc.free_bytes(os.path.join(tempfile.gettempdir(), "not", "there", "yet")))


class Unity(unittest.TestCase):
    def make_unity(self, root, version="6000.6.10f1", engines=()):
        editor = os.path.join(root, version, "Editor")
        os.makedirs(os.path.join(editor, "Data", "PlaybackEngines"))
        for name in engines:
            os.mkdir(os.path.join(editor, "Data", "PlaybackEngines", name))
        unity = os.path.join(editor, "Unity")
        open(unity, "w").close()
        return unity

    def test_candidates(self):
        found = sc.unity_candidates("windows", {"ProgramFiles": r"D:\Apps"})
        self.assertEqual(found[0], os.path.join(r"D:\Apps", "Unity", "Hub", "Editor", "6000.6.10f1", "Editor", "Unity.exe"))
        self.assertTrue(sc.unity_candidates("linux", {})[0].endswith(os.path.join("6000.6.10f1", "Editor", "Unity")))

    def test_version_from_the_program_or_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            unity = self.make_unity(d)
            self.assertTrue(sc.check_unity(unity, ran("6000.6.10f1\n"), "linux").ok)
            self.assertFalse(sc.check_unity(unity, ran("6000.0.58f2\n"), "linux").ok)
            self.assertTrue(sc.check_unity(unity, ran(""), "linux").ok)  # from the folder name
            other = self.make_unity(d, "custom")
            self.assertIsNone(sc.check_unity(other, ran(""), "linux").ok)
        self.assertFalse(sc.check_unity("", ran(""), "linux").ok)
        self.assertFalse(sc.check_unity("/no/such/Unity", ran(""), "linux").ok)

    def test_installed_modules(self):
        with tempfile.TemporaryDirectory() as d:
            unity = self.make_unity(d, engines=("LinuxStandaloneSupport", "windowsstandalonesupport", "iOSSupport"))
            self.assertEqual(sc.installed_modules(unity, "linux"), {"linux", "windows", "ios"})
        self.assertEqual(sc.installed_modules("/no/such/Unity", "linux"), set())


class AssetRipper(unittest.TestCase):
    def test_program(self):
        with tempfile.TemporaryDirectory() as d:
            program = os.path.join(d, "AssetRipper.GUI.Free")
            with open(program, "w") as f:
                f.write("#!/bin/sh\n")
            if os.name != "nt":  # Windows has no permission to run to take away
                os.chmod(program, 0o644)
                self.assertEqual(sc.check_assetripper(program, "linux").fix, "make-executable")
                sc.make_executable(program)
                self.assertTrue(os.stat(program).st_mode & stat.S_IXUSR)
            self.assertTrue(sc.check_assetripper(program, "linux").ok)
            self.assertTrue(sc.check_assetripper(d, "linux").ok)  # the unpacked folder will do
            self.assertFalse(sc.check_assetripper(program, "windows").ok)  # wants the .exe
            other = os.path.join(d, "Other")
            open(other, "w").close()
            self.assertFalse(sc.check_assetripper(other, "linux").ok)
        self.assertFalse(sc.check_assetripper("", "linux").ok)

    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            archive = os.path.join(d, "AssetRipper_linux_x64.tar.xz")
            with open(archive, "wb") as f:
                f.write(b"not the release")
            self.assertFalse(sc.check_archive(archive).ok)
            digest = hashlib.sha256(b"not the release").hexdigest()
            saved = dict(sc.ASSETRIPPER_ARCHIVES)
            try:
                sc.ASSETRIPPER_ARCHIVES["AssetRipper_test.zip"] = digest
                self.assertTrue(sc.check_archive(archive).ok)
            finally:
                sc.ASSETRIPPER_ARCHIVES.clear()
                sc.ASSETRIPPER_ARCHIVES.update(saved)
            self.assertFalse(sc.check_archive(os.path.join(d, "missing.zip")).ok)


class GameCopy(unittest.TestCase):
    def ipa(self, folder, info=INFO, app="Payload/Game.app/"):
        path = os.path.join(folder, "copy.ipa")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(app + "Info.plist", plistlib.dumps(info))
            z.writestr(app + "Data/data.unity3d", b"x")
        return path

    def test_ipa(self):
        with tempfile.TemporaryDirectory() as d:
            found = sc.check_game(self.ipa(d))
            self.assertTrue(found.ok)
            self.assertEqual((found.bundle, found.version), ("com.glu.indesttm", "3.0.1"))
            os.remove(os.path.join(d, "copy.ipa"))
            self.assertFalse(sc.check_game(self.ipa(d, dict(INFO, CFBundleVersion="2.6.0"))).ok)
            os.remove(os.path.join(d, "copy.ipa"))
            self.assertFalse(sc.check_game(self.ipa(d, app="Other/Game.app/")).ok)

    def test_folders_and_bad_files(self):
        with tempfile.TemporaryDirectory() as d:
            app = os.path.join(d, "Payload", "Game.app")
            os.makedirs(app)
            with open(os.path.join(app, "Info.plist"), "wb") as f:
                plistlib.dump(INFO, f)
            self.assertTrue(sc.check_game(d).ok)
            self.assertTrue(sc.check_game(app).ok)
            junk = os.path.join(d, "junk.ipa")
            with open(junk, "wb") as f:
                f.write(b"not a zip")
            self.assertFalse(sc.check_game(junk).ok)
        self.assertFalse(sc.check_game("").ok)
        self.assertFalse(sc.check_game("/no/such/copy.ipa").ok)


class ProjectFolder(unittest.TestCase):
    def test_folder_rules(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(sc.check_out(os.path.join(d, "new"), "linux").ok)
            self.assertTrue(sc.check_out(d, "linux").ok)  # empty
            open(os.path.join(d, "file"), "w").close()
            self.assertFalse(sc.check_out(d, "linux").ok)  # not empty
            self.assertFalse(sc.check_out(os.path.join(d, "file"), "linux").ok)
            self.assertFalse(sc.check_out(os.path.join(d, "game", "out"), "linux", game=os.path.join(d, "game")).ok)
            self.assertIsNone(sc.check_out(os.path.join(d, "x" * 120), "windows").ok)  # long path warning
            self.assertTrue(sc.check_out(os.path.join(d, "x" * 120), "linux").ok)
        self.assertFalse(sc.check_out(os.path.join(KIT, "out"), "linux").ok)
        self.assertFalse(sc.check_out("", "linux").ok)


class Logs(unittest.TestCase):
    def test_trying_again_keeps_the_log_of_the_last_try(self):
        with tempfile.TemporaryDirectory() as d:
            first = sc.new_log(d, "android", now=1000)
            open(first, "w").close()
            second = sc.new_log(d, "android", now=1000)  # the same second
            self.assertNotEqual(first, second)
            self.assertTrue(os.path.isfile(first))
            self.assertTrue(os.path.basename(first).startswith("android-"))

    def test_only_the_newest_logs_of_each_kind_stay(self):
        with tempfile.TemporaryDirectory() as d:
            made = []
            for i in range(8):
                path = sc.new_log(d, "ios", keep=3, now=1000 + i)
                open(path, "w").close()
                os.utime(path, (1000 + i, 1000 + i))
                made.append(path)
            other = os.path.join(d, "ios-install-20260101-000000.log")
            mine = os.path.join(d, "notes.log")
            for path in (other, mine):
                open(path, "w").close()
            sc.new_log(d, "ios", keep=3, now=2000)
            self.assertEqual(sorted(os.listdir(d)), sorted(
                [os.path.basename(p) for p in made[-2:]] + [os.path.basename(other), "notes.log"]))

    def test_a_folder_not_made_yet(self):
        with tempfile.TemporaryDirectory() as d:
            path = sc.new_log(os.path.join(d, "logs"), "port")
            sc.note_in_log(path, "Couldn't start Unity: no such file")
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "[setup assistant] Couldn't start Unity: no such file\n")


class Resume(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.root)
        self.unity = self.touch("Unity")
        self.assetripper = self.touch("AssetRipper.GUI.Free")
        self.game = self.touch("Indestructible.ipa")
        self.out = os.path.join(self.root, "port")

    def touch(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").close()
        return path

    def state(self, **values):
        state = {"agreed": True, "requirements_ok": True, "unity": self.unity, "assetripper": self.assetripper,
                 "game": self.game, "out": self.out}
        state.update(values)
        return state

    def test_first_steps(self):
        self.assertEqual(sc.resume({}), (sc.WELCOME, ""))
        self.assertEqual(sc.resume({"agreed": True}), (sc.REQUIREMENTS, ""))
        self.assertEqual(sc.resume(self.state(requirements_ok=False)), (sc.REQUIREMENTS, ""))
        self.assertEqual(sc.resume(self.state(game="", out="")), (sc.YOUR_COPY, ""))

    def test_moved_tools_and_copy(self):
        os.remove(self.unity)
        self.assertEqual(sc.resume(self.state())[0], sc.REQUIREMENTS)
        self.assertIn("Unity", sc.resume(self.state())[1])
        self.touch("Unity")
        os.remove(self.assetripper)
        self.assertIn("AssetRipper", sc.resume(self.state())[1])
        self.touch("AssetRipper.GUI.Free")
        os.remove(self.game)
        self.assertEqual(sc.resume(self.state())[0], sc.YOUR_COPY)

    def test_project(self):
        self.assertEqual(sc.resume(self.state()), (sc.MAKE_PROJECT, ""))
        self.touch("port", "assetripper.log")
        self.assertEqual(sc.resume(self.state()), (sc.MAKE_PROJECT, "stopped"))
        self.assertEqual(sc.resume(self.state(project_done=True))[0], sc.YOUR_COPY)
        os.makedirs(os.path.join(self.out, "ExportedProject", "Assets"))
        self.assertEqual(sc.resume(self.state(project_done=True)), (sc.BUILD, "back"))
        os.remove(self.game)  # once the project is made, the copy isn't needed
        self.assertEqual(sc.resume(self.state(project_done=True)), (sc.BUILD, "back"))

    def test_leftovers(self):
        self.assertEqual(sc.leftovers(self.out), ([], []))
        self.touch("port", "ExportedProject", "Assets", "a.asset")
        self.touch("port", "assetripper.log")
        os.chmod(self.touch("port", "game", "Payload", "read-only"), stat.S_IREAD)
        self.assertEqual(sc.leftovers(self.out), (["ExportedProject", "assetripper.log", "game"], []))
        sc.empty_leftovers(self.out)
        self.assertEqual(os.listdir(self.out), [])
        self.assertEqual(sc.check_out(self.out).ok, True)

    def test_leftovers_never_touch_other_files(self):
        self.touch("port", "ExportedProject", "Assets", "a.asset")
        mine = self.touch("port", "my notes.txt")
        self.assertEqual(sc.leftovers(self.out), (["ExportedProject"], ["my notes.txt"]))
        with self.assertRaises(OSError):
            sc.empty_leftovers(self.out)
        self.assertTrue(os.path.isfile(mine))
        self.assertTrue(os.path.isdir(os.path.join(self.out, "ExportedProject")))

    def test_leftovers_dont_follow_links(self):
        if not hasattr(os, "symlink") or sc.host() == "windows":
            self.skipTest("symbolic links")
        elsewhere = self.touch("elsewhere", "keep.txt")
        os.makedirs(self.out)
        os.symlink(os.path.dirname(elsewhere), os.path.join(self.out, "game"))
        sc.empty_leftovers(self.out)
        self.assertTrue(os.path.isfile(elsewhere))
        self.assertEqual(os.listdir(self.out), [])


class IOS(unittest.TestCase):
    def test_in_step_with_build_ios_sh_and_the_docs(self):
        with open(sc.IOS_SCRIPT, encoding="utf-8") as f:
            script = f.read()
        written = set(re.findall(r'\$OUT/([\w.-]+)', script))
        written.discard("il2cpp-cache-")  # il2cpp-cache-$CONFIG_LOWER
        self.assertEqual(written | {"il2cpp-cache-release", "il2cpp-cache-debug"}, set(sc.IOS_OUTPUTS))
        self.assertEqual(re.findall(r'^\s*step "([1-5])/5', script, re.M), ["1", "2", "3", "4", "5", "5"])
        with open(os.path.join(KIT, "docs", "BUILDING.md"), encoding="utf-8") as f:
            building = f.read()
        self.assertIn(sc.XTOOL_SHA256, building)
        self.assertIn(sc.XTOOL_VERSION, building)

    def test_bundle_id(self):
        self.assertTrue(sc.check_bundle_id("com.yourname.indestructible").ok)
        for bad in ("", "indestructible", "com..x", "com.you name.x", "com.x.", "COM.GLU.INDESTTM"):
            self.assertFalse(sc.check_bundle_id(bad).ok, bad)

    def test_xtool_beta(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder)
        fake = os.path.join(folder, "xtool-x86_64.AppImage")
        with open(fake, "wb") as f:
            f.write(b"not xtool")
        self.assertFalse(sc.check_xtool_beta("").ok)
        self.assertFalse(sc.check_xtool_beta(fake + ".missing").ok)
        self.assertIn("SHA-256", sc.check_xtool_beta(fake).detail)

    def test_clang(self):
        if sc.host() == "windows":
            self.skipTest("iOS builds run on Linux")
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder)
        self.assertFalse(sc.check_clang("").ok)
        self.assertIn("clang", sc.check_clang(folder).detail)
        for name in ("clang", "llvm-ar"):
            path = os.path.join(folder, name)
            with open(path, "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(path, 0o755)
        self.assertTrue(sc.check_clang(folder, ran("  aarch64    - AArch64\n  x86-64     - 64-bit X86\n")).ok)
        self.assertFalse(sc.check_clang(folder, ran("  x86-64     - 64-bit X86\n")).ok)

    def test_iphone_and_session(self):
        self.assertFalse(sc.check_iphone("").ok)
        self.assertTrue(sc.check_iphone("xtool", ran("Someone's iPhone [usb]: 00008101-000A\n")).ok)
        found = sc.check_iphone("xtool", ran("Someone's iPhone [usb]: 00008101-000A\n"))
        self.assertNotIn("Someone", found.detail)  # the device's name isn't shown
        self.assertFalse(sc.check_iphone("xtool", ran("")).ok)
        self.assertIsNone(sc.check_iphone("xtool", ran("", 1)).ok)
        signed = sc.check_xtool_session("xtool", ran("Logged in.\n- Apple ID: someone@example.com\n"))
        self.assertTrue(signed.ok)
        self.assertNotIn("someone", signed.detail + signed.fix)  # nor the account
        self.assertFalse(sc.check_xtool_session("xtool", ran("Not logged in.\n", 1)).ok)

    def test_command_and_steps(self):
        command = sc.ios_command("/u/Unity", "/x/xtool.AppImage", "/usr/bin/xtool", "/p/ExportedProject",
                                 "/p/ios-icons", "/b/ios", "com.you.indestructible", "/s/usr/bin", True)
        self.assertEqual(command[:2], ["env", "UNITY=/u/Unity"])
        self.assertIn("XTOOL_BETA=/x/xtool.AppImage", command)
        self.assertEqual(command[-1], "--install")
        self.assertEqual(command[command.index("--bundle-id") + 1], "com.you.indestructible")
        no_install = sc.ios_command("/u", "/x", "", "/p", "/i", "/o", "com.a.b", "/s", False)
        self.assertNotIn("--install", no_install)
        self.assertFalse([a for a in no_install if a.startswith("XTOOL=")])
        self.assertEqual(sc.ios_step_of("== 4/5 xtool build (release)"), 3)
        self.assertIsNone(sc.ios_step_of("Building Release with bundle id x"))
        self.assertEqual(sc.ios_ipa("/b/ios"), os.path.join("/b/ios", "Xcode-Linux", "xtool", "Indestructible.ipa"))

    def test_install_problems(self):
        line = ('Error: StatusError(name: "ApplicationVerificationFailed", details: Optional("This device has '
                'reached the maximum number of installed apps using a free developer profile: {(...)}"))')
        self.assertIn("3 apps", sc.install_problem(line))
        self.assertEqual(sc.install_problem("[Installing]  87%"), "")
        self.assertEqual(sc.install_command("xtool", "/b/a.ipa"), ["xtool", "install", "--usb", "/b/a.ipa"])

    def test_replacing_a_previous_build(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, folder)
        out = sc.ios_out(folder)
        for name in ("Xcode/a", "Native/libGameAssembly.a", "xtool-build.log"):
            path = os.path.join(out, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()
        self.assertEqual(sc.leftovers(out, sc.IOS_OUTPUTS)[1], [])
        sc.empty_leftovers(out, sc.IOS_OUTPUTS)
        self.assertEqual(os.listdir(out), [])


class Commands(unittest.TestCase):
    def test_port_command(self):
        command = sc.port_command("/g.ipa", "/ar/AssetRipper.GUI.Free", "/out", "/u/Unity", python="py")
        self.assertEqual(command[:3], ["py", "-I", os.path.join(sc.TOOLS, "port.py")])
        self.assertEqual(command[3:], ["--game", "/g.ipa", "--assetripper", "/ar/AssetRipper.GUI.Free",
                                       "--unity", "/u/Unity", "--out", "/out"])

    def test_build_commands(self):
        linux = sc.build_command("Unity", "P", "linux", "B", "L")
        self.assertEqual(linux, ["Unity", "-batchmode", "-quit", "-projectPath", "P", "-buildTarget", "Linux64",
                                 "-executeMethod", "BuildLinux.Build", "-linuxOutput",
                                 os.path.join("B", "linux", "Indestructible.x86_64"), "-logFile", "L"])
        self.assertEqual(sc.build_output("B", "web"), os.path.join("B", "web"))

    def test_command_text_quotes_spaces(self):
        self.assertEqual(sc.command_text(["a", "b c", 'd"e']), 'a "b c" "d\\"e"')

    def test_step_of(self):
        self.assertEqual(sc.step_of("== Checking the game copy\n"), 0)
        self.assertEqual(sc.step_of("== Converting the particle effects in Unity"), 12)
        self.assertIsNone(sc.step_of("== Something else"))
        self.assertIsNone(sc.step_of("Checking the game copy"))

    def test_defaults_per_system(self):
        self.assertEqual(sc.default_targets("windows"), ["windows"])
        self.assertEqual(sc.default_targets("linux"), ["linux"])
        self.assertTrue(sc.ios_available("linux"))
        self.assertFalse(sc.ios_available("windows"))
        self.assertIn("creationflags", sc.popen_options("windows"))
        self.assertIn("start_new_session", sc.popen_options("linux"))

    def test_stop_ends_the_whole_group(self):
        if sc.host() == "windows":
            self.skipTest("POSIX process groups")
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **sc.popen_options())
        sc.stop(process)
        self.assertIsNotNone(process.wait(10))


if __name__ == "__main__":
    unittest.main()
