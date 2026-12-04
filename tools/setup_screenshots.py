#!/usr/bin/env python3
"""Makes the screenshots of the setup assistant that docs/SETUP_ASSISTANT.md shows (maintainer only).

    xvfb-run -a -s "-screen 0 1600x1000x24" python3 -I tools/setup_screenshots.py docs/media/setup   # Linux, no desktop
    python3 -I tools/setup_screenshots.py docs/media/setup     # on the desktop (Linux or Windows)

It opens the real assistant (tools/setup_gui.py) with sample data: user "you", sample paths, tools that
look installed, and steps that look under way. Nothing runs: no game, Unity, AssetRipper or xtool is
needed or touched, no account or device is asked about, and the real saved state is left alone. Each
screen is saved as a small PNG with no metadata; tools/check_repo.py accepts only the names it lists.
The screenshots show only the assistant's window: never the game, its icon or a build running.
"""
import os
import shutil
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import check_repo  # noqa: E402
import setup_gui as gui  # noqa: E402

sc = gui.sc


def sample(host):
    """Sample paths, as a user called "you" would have them."""
    if host == "windows":
        home = "C:\\Users\\you"
        return dict(home=home, unity="C:\\Program Files\\Unity\\Hub\\Editor\\6000.6.10f1\\Editor\\Unity.exe",
                    assetripper=home + "\\Apps\\AssetRipper\\AssetRipper.GUI.Free.exe",
                    archive="AssetRipper_win_x64.zip", game=home + "\\Games\\Indestructible-3.0.1.ipa",
                    out="C:\\indestructible-port", sep="\\")
    home = "/home/you"
    return dict(home=home, unity=home + "/Unity/Hub/Editor/6000.6.10f1/Editor/Unity",
                assetripper=home + "/Apps/AssetRipper/AssetRipper.GUI.Free", archive="AssetRipper_linux_x64.tar.xz",
                game=home + "/Games/Indestructible-3.0.1.ipa", out=home + "/indestructible-port", sep="/",
                xtool=home + "/Apps/xtool-x86_64.AppImage", clang=home + "/swift/usr/bin")


def stand_in(host, s, state):
    """Every check answers as on a computer with everything installed; nothing is run or read."""
    ok = sc.Check
    modules = {"linux", "windows", "android", "web", "macos"} | ({"ios"} if host == "linux" else set())
    sc.config_dir = lambda *a, **k: state
    sc.find_unity = lambda *a, **k: s["unity"]
    sc.check_python = lambda *a, **k: ok(True, "3.12.3")
    sc.check_pillow = lambda *a, **k: ok(True, "11.3.0")
    sc.check_unity = lambda unity, *a, **k: ok(True, unity)
    sc.installed_modules = lambda *a, **k: set(modules)
    sc.check_assetripper = lambda path, *a, **k: ok(True, path)
    sc.check_space = lambda *a, **k: ok(True, "212 GB free")
    sc.check_game = lambda *a, **k: sc.GameCopy(True, "Indestructible 3.0.1 found", "", "com.glu.indesttm", "3.0.1")
    sc.check_out = lambda *a, **k: ok(True, "New folder")
    sc.find_clang_dir = lambda *a, **k: s.get("clang", "")
    sc.find_xtool = lambda *a, **k: "/usr/local/bin/xtool"
    sc.check_ios_sdk = lambda *a, **k: ok(True, "From xtool setup")
    sc.check_clang = lambda *a, **k: ok(True, "clang and llvm-ar found; builds for arm64")
    sc.check_xtool_beta = lambda *a, **k: ok(True, "SHA-256 matches the one in BUILDING.md")
    sc.check_xtool_session = lambda *a, **k: ok(True, "Signed in, in xtool. This setup never sees your account")
    sc.check_iphone = lambda *a, **k: ok(True, "Connected over USB")


class Busy:
    """Stands for a tool under way."""

    class process:  # noqa: N801  (what Runner.process offers)
        @staticmethod
        def poll():
            return None

    cancelled = False


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = sys.argv[1]
    os.makedirs(folder, exist_ok=True)
    from PIL import Image, ImageGrab

    host = gui.HOST
    s = sample(host)
    state = tempfile.mkdtemp(prefix="setup-screenshots-")
    stand_in(host, s, state)
    app = gui.App()
    app.geometry("+0+0")
    # The screenshots copy the screen where the window is: keep anything else (a Start menu Windows opens
    # by itself on a first logon, a notification) from covering it.
    app.attributes("-topmost", True)
    made = []

    def shot(name):
        name = "%s-%s.png" % (host, name)
        if name not in check_repo.SCREENSHOT_NAMES:
            sys.exit("%s isn't in SCREENSHOT_NAMES in tools/check_repo.py" % name)
        app.lift()
        d = dialog()
        if d:  # an open dialog stays above the window, and keeps the focus
            d.attributes("-topmost", True)
            d.lift()
        else:
            app.focus_force()
        app.update()
        app.update_idletasks()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        if x + app.winfo_width() > app.winfo_screenwidth() or y + app.winfo_height() > app.winfo_screenheight():
            # Whatever lies past the screen's edge would come out black.
            sys.exit("The screen (%dx%d) is smaller than the window: use a bigger one, such as "
                     "xvfb-run's -s \"-screen 0 1600x1000x24\"" % (app.winfo_screenwidth(), app.winfo_screenheight()))
        image = ImageGrab.grab(bbox=(x, y, x + app.winfo_width(), y + app.winfo_height()))
        # A palette keeps the flat colors exact and the file small; saved without any metadata.
        image = image.convert("RGB").quantize(256, dither=Image.Dither.NONE)
        path = os.path.join(folder, name)
        image.save(path, optimize=True)
        made.append((path, os.path.getsize(path)))

    def dialog():
        found = [w for w in app.winfo_children() if isinstance(w, gui.tk.Toplevel)]
        return found[0] if found else None

    def welcome():
        w = app.screens[sc.WELCOME]
        w.own.set(True)
        w.keep.set(True)
        w.update_next()
        shot("01-welcome")
        app.save(agreed=True, unity=s["unity"], assetripper=s["assetripper"], archive_for=s["assetripper"],
                 archive_name="%s from the AssetRipper %s release" % (s["archive"], sc.ASSETRIPPER_VERSION))
        app.show(sc.REQUIREMENTS)

    def your_copy():
        shot("02-requirements")
        app.save(requirements_ok=True)
        app.show(sc.YOUR_COPY)
        app.screens[sc.YOUR_COPY].game.set(s["game"])
        app.screens[sc.YOUR_COPY].out.set(s["out"])

    def project():
        shot("03-your-copy")
        app.save(game=s["game"], out=s["out"])
        app.show(sc.MAKE_PROJECT)
        m = app.screens[sc.MAKE_PROJECT]
        m.runner, m.started = Busy(), time.time() - 134
        m.log.configure(state="normal")
        m.log.delete("1.0", "end")
        m.log.configure(state="disabled")
        for title in sc.PORT_STEPS[:7]:
            m.line("== " + title)
        m.tick()

    def build():
        shot("04-project")
        m = app.screens[sc.MAKE_PROJECT]
        m.runner = None
        app.save(project_done=True)
        app.show(sc.BUILD)

    def ios_notice():
        shot("05-build")

        def inside():
            d = dialog()
            for widget in d.winfo_children() + [c for w in d.winfo_children() for c in w.winfo_children()]:
                if isinstance(widget, gui.tk.Checkbutton):
                    widget.invoke()
            shot("05b-ios-notice")
            d.buttons[True].invoke()
        app.after(800, inside)
        app.save(ios_bundle="com.yourname.indestructible", ios_clang=s["clang"], ios_xtool=s["xtool"],
                 ios_install=True)
        app.screens[sc.BUILD].turn_ios_on()

    def building():
        shot("05c-ios-options")
        b = app.screens[sc.BUILD]
        b.show_table()
        b.chosen["linux"].set(True)
        b.chosen["ios"].set(True)
        b.runner, b.state_of = True, {"linux": (True, "DONE"), "ios": (None, "STEP 4 OF 5")}
        b.draw()
        b.log.configure(state="normal")
        b.log.delete("1.0", "end")
        b.log.configure(state="disabled")
        ios = sc.ios_out(os.path.join(s["out"], "builds"))
        for line in ("== 1/5 Unity export -> %s/Xcode" % ios, "== 2/5 il2cpp (Release) -> %s/Native" % ios,
                     "== 3/5 Xcode project for xtool -> %s/Xcode-Linux" % ios, "== 4/5 xtool build (release)"):
            app.write_log(b.log, line)
        b.bar_text.configure(text="iOS · xtool build · 04:12")

    def done():
        shot("05d-building")
        b = app.screens[sc.BUILD]
        b.runner = None
        builds = os.path.join(s["out"], "builds")
        b.made = {"linux": sc.build_output(builds, "linux"), "ios": sc.ios_ipa(sc.ios_out(builds))}
        app.save(made=b.made, ios_installed=True)
        app.show(sc.DONE)

    def done_here():  # where iOS can't be built: this computer's platform only
        shot("05-build")
        b = app.screens[sc.BUILD]
        b.made = {host: sc.build_output(os.path.join(s["out"], "builds"), host)}
        app.save(made=b.made)
        app.show(sc.DONE)

    def android_building():
        shot("06-done")
        b = app.screens[sc.BUILD]
        app.show(sc.BUILD)
        for key, var in b.chosen.items():
            var.set(key in (host, "android"))
        builds = os.path.join(s["out"], "builds")
        b.runner, b.state_of = True, {host: (True, "DONE"), "android": (None, "BUILDING")}
        b.draw()
        b.log.configure(state="normal")
        b.log.delete("1.0", "end")
        b.log.configure(state="disabled")
        command = sc.build_command(s["unity"], os.path.join(s["out"], "ExportedProject"), "android", builds,
                                   os.path.join(builds, "logs", "android.log"))
        app.write_log(b.log, "$ " + sc.command_text(command))
        b.bar_text.configure(text="Building Android · 03:41")

    def android_done():
        shot("07-android-building")
        b = app.screens[sc.BUILD]
        b.runner = None
        builds = os.path.join(s["out"], "builds")
        b.made = {host: sc.build_output(builds, host), "android": sc.build_output(builds, "android")}
        app.save(made=b.made)
        app.show(sc.DONE)

    def last():
        shot("08-android-done")
        app.destroy()

    if sc.ios_available(host):
        steps = [welcome, your_copy, project, build, ios_notice, building, done, android_building, android_done,
                 last]
    else:
        steps = [welcome, your_copy, project, build, done_here, android_building, android_done, last]

    def run(i=0):
        steps[i]()
        if i + 1 < len(steps):
            app.after(1500, run, i + 1)

    app.after(1500, run)
    try:
        app.mainloop()
    finally:
        shutil.rmtree(state, ignore_errors=True)
    for path, size in made:
        print("%6d KB  %s" % (size // 1024, path))


if __name__ == "__main__":
    main()
