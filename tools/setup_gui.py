#!/usr/bin/env python3
"""Setup assistant: makes the port's Unity project from your copy of the game and builds it, in a window,
for people who'd rather not use a terminal.

    python3 tools/setup_gui.py          (Linux)
    py tools\\setup_gui.py               (Windows)

It runs the kit's own tools with the commands docs/BUILDING.md gives ("Show command" shows each one) and
nothing else: it doesn't download, install or upload anything, and it never asks for an account.
What it checks lives in setup_checks.py, which has tests.
"""
import math
import re
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

try:
    import tkinter as tk
    from tkinter import filedialog
    import tkinter.font as tkfont
except ImportError:
    sys.exit("The setup assistant needs Tkinter, which this Python doesn't have.\n"
             "  Debian, Ubuntu: sudo apt install python3-tk\n"
             "  Fedora:         sudo dnf install python3-tkinter\n"
             "  Arch:           sudo pacman -S tk\n"
             "Or use the command line tools: see docs/BUILDING.md.")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import setup_checks as sc  # noqa: E402

HOST = sc.host()
NOTE_WRAP = 390  # the platform table's last column, in unscaled pixels: its notes wrap there
KIT = sc.KIT
STEPS = ("Welcome", "Requirements", "Your copy", "Make the project", "Build", "Done")

C = dict(bg="#121821", rail="#0a0e13", panel="#0d1218", line="#30363d", text="#e6edf3", muted="#9da7b3",
         accent="#ff7a1a", accent_dim="#4a3424", link="#ff9a4d", ok="#3fb950", warn="#d29922", info="#58a6ff",
         gray="#8b949e", edge="#6e7b8f", active="#1b2230", done_bg="#10221a", done_line="#2f5a3a",
         keep_bg="#24170e")
CONDENSED = ("Barlow Condensed", "Bahnschrift SemiBold Condensed", "Bahnschrift Condensed", "DejaVu Sans Condensed",
             "Liberation Sans Narrow", "Roboto Condensed", "Arial Narrow")
STATUS = {True: ("READY", C["ok"]), False: ("NEEDED", C["warn"]), None: ("CHECK", C["gray"])}


def up(text):
    """Capitals for titles and buttons, keeping Apple's spelling of iOS and iPhone."""
    return re.sub(r"\bIPHONE\b", "iPhone", re.sub(r"\bIOS\b", "iOS", text.upper()))


def doc(name):
    """Open one of the kit's own documents (they're in the folder the kit was unpacked to)."""
    open_path(os.path.join(KIT, *name.split("/")))


def open_path(path):
    """Open a file or folder with the program this computer uses for it."""
    if HOST == "windows":
        os.startfile(path)  # noqa: S606  (a path the assistant made or the kit holds)
    elif HOST == "macos":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Runner:
    """Runs one tool, sends its output lines to the window, and can stop it with everything it started."""

    def __init__(self, app, command, log, on_line, on_done, capture=True):
        self.app, self.process, self.cancelled = app, None, False
        os.makedirs(os.path.dirname(log), exist_ok=True)
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        out = subprocess.PIPE if capture else subprocess.DEVNULL
        self.process = subprocess.Popen(command, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                        text=True, encoding="utf-8", errors="replace", bufsize=1, env=env,
                                        **sc.popen_options())
        self.reader = threading.Thread(target=self.read, args=(log, on_line), daemon=True)
        if capture:
            self.reader.start()
        threading.Thread(target=self.wait, args=(on_done, capture), daemon=True).start()

    def read(self, log, on_line):
        with open(log, "a", encoding="utf-8") as f:
            for line in self.process.stdout:
                f.write(line)
                f.flush()
                self.app.later(on_line, line.rstrip("\n"))

    def wait(self, on_done, capture):
        # The end of the tool, not of its output: a program it started (Unity's licensing client, say) can keep
        # the output open long after the tool has finished.
        code = self.process.wait()
        if capture:
            self.reader.join(5)
        self.app.later(on_done, code)

    def cancel(self):
        self.cancelled = True
        threading.Thread(target=sc.stop, args=(self.process,), daemon=True).start()


class App(tk.Tk):
    def __init__(self):
        tk.Tk.__init__(self)
        self.title("Indestructible Port Kit Setup")
        self.configure(bg=C["bg"])
        self.messages = queue.Queue()
        self.state_dir = sc.config_dir()
        self.state = sc.load_state(self.state_dir)
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96.0)
        self.geometry("%dx%d" % (1040 * self.scale, 700 * self.scale))
        self.minsize(int(960 * self.scale), int(660 * self.scale))
        self.make_fonts()
        self.option_add("*Font", self.f_body)
        self.bind_class("Button", "<Return>", lambda e: e.widget.invoke())
        self.bind_class("Checkbutton", "<Return>", lambda e: e.widget.invoke())

        self.rail = tk.Canvas(self, width=int(230 * self.scale), bg=C["rail"], highlightthickness=0)
        self.rail.pack(side="left", fill="y")
        self.rail.bind("<Configure>", lambda e: self.draw_rail())
        main = tk.Frame(self, bg=C["bg"])
        main.pack(side="left", fill="both", expand=True)
        self.bar = tk.Frame(main, bg=C["rail"], height=int(84 * self.scale), highlightthickness=0)
        self.bar.pack(side="bottom", fill="x")
        self.bar.pack_propagate(False)
        tk.Frame(main, bg=C["line"], height=1).pack(side="bottom", fill="x")
        self.content = tk.Frame(main, bg=C["bg"])
        self.content.pack(side="top", fill="both", expand=True, padx=int(36 * self.scale), pady=(int(26 * self.scale), 12))

        self.screens = [Welcome(self), Requirements(self), YourCopy(self), MakeProject(self), Build(self), Done(self)]
        self.current, self.note_box = None, None
        self.resume()
        self.after(100, self.poll)
        self.protocol("WM_DELETE_WINDOW", self.close)

    # ------------------------------------------------------------ plumbing

    def later(self, fn, *args):
        """Run fn in the window's thread (tools and checks run in their own threads)."""
        self.messages.put((fn, args))

    def poll(self):
        """Handle what the tools' threads sent; one failing message must not stop the others."""
        try:
            while True:
                fn, args = self.messages.get_nowait()
                try:
                    fn(*args)
                except Exception:  # noqa: BLE001  (report it and keep the window working)
                    traceback.print_exc()
        except queue.Empty:
            pass
        finally:
            self.after(100, self.poll)

    def save(self, **values):
        self.state.update(values)
        try:
            sc.save_state(self.state_dir, self.state)
        except OSError:
            pass

    def busy(self):
        """The screens whose tool is running (Build holds True between two builds)."""
        return [s for s in self.screens if getattr(s, "runner", None) is True or getattr(s, "emptying", False) or (
            isinstance(getattr(s, "runner", None), Runner) and s.runner.process.poll() is None)]

    def close(self):
        busy = self.busy()
        if busy:
            if not Dialog.ask(self, "STOP AND CLOSE?", "A tool is still running. Closing stops it, and what it was "
                              "making will be left unfinished.", "STOP AND CLOSE"):
                return
            for screen in busy:
                if isinstance(getattr(screen, "runner", None), Runner):
                    screen.runner.cancel()
        self.destroy()

    # ------------------------------------------------------------ fonts and widgets

    def make_fonts(self):
        families = set(tkfont.families(self))
        body = tkfont.nametofont("TkDefaultFont").actual("family")
        cond = next((f for f in CONDENSED if f in families), body)
        mono = tkfont.nametofont("TkFixedFont").actual("family")
        self.f_body = tkfont.Font(self, family=body, size=11)
        self.f_small = tkfont.Font(self, family=body, size=10)
        self.f_bold = tkfont.Font(self, family=body, size=11, weight="bold")
        self.f_mono = tkfont.Font(self, family=mono, size=10)
        self.f_hero = tkfont.Font(self, family=cond, size=34, weight="bold")
        self.f_h1 = tkfont.Font(self, family=cond, size=26, weight="bold")
        self.f_h2 = tkfont.Font(self, family=cond, size=15, weight="bold")
        self.f_label = tkfont.Font(self, family=cond, size=11, weight="bold")
        self.f_button = tkfont.Font(self, family=cond, size=15, weight="bold")
        self.f_small_button = tkfont.Font(self, family=cond, size=11, weight="bold")
        self.f_step = tkfont.Font(self, family=cond, size=13, weight="bold")

    def px(self, n):
        return int(n * self.scale)

    def label(self, parent, text, font=None, fg=None, wrap=0, **kw):
        return tk.Label(parent, text=text, font=font or self.f_body, fg=fg or C["text"], bg=kw.pop("bg", C["bg"]),
                        justify="left", anchor="w", wraplength=self.px(wrap) if wrap else 0, **kw)

    def caps(self, parent, text, fg=None, bg=None):
        return self.label(parent, up(text), self.f_label, fg or C["muted"], bg=bg or C["bg"])

    def button(self, parent, text, command, kind="ghost", small=False, bg=None):
        bg = bg or (C["rail"] if parent in (self.bar,) else C["bg"])
        # The outline is a 1-pixel frame around the button: Tk on Windows draws a button's own highlight
        # ring only while it has the focus, so ghost buttons would have no edge there.
        wrap = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=bg, highlightcolor=C["accent"])
        b = tk.Button(wrap, text=up(text), command=command, font=self.f_small_button if small else self.f_button,
                      relief="flat", bd=0, cursor="hand2", padx=self.px(12 if small else 20),
                      pady=self.px(3 if small else 8), highlightthickness=0)
        b.pack()
        b.wrap, b.edge, b.kind = wrap, bg, kind
        for name in ("pack", "pack_configure", "pack_forget", "grid", "grid_configure", "grid_forget"):
            setattr(b, name, getattr(wrap, name))  # callers place the button; the frame goes with it
        b.bind("<FocusIn>", lambda e: wrap.configure(highlightbackground=C["accent"]), add="+")
        b.bind("<FocusOut>", lambda e: self.outline(b), add="+")
        if kind == "primary":
            b.configure(bg=C["accent"], fg="#111418", activebackground="#ff9a4d", activeforeground="#111418",
                        disabledforeground="#a08a78")
        else:
            b.configure(bg=bg, fg=C["text"], activebackground=C["active"], activeforeground=C["text"],
                        disabledforeground=C["edge"])
        self.outline(b)
        return b

    def outline(self, button):
        button.wrap.configure(highlightbackground=C["edge"] if button.kind != "primary" else button.edge)

    def enable(self, button, on):
        if button is None or not button.winfo_exists():
            return
        button.configure(state="normal" if on else "disabled")
        if button.kind == "primary":
            button.configure(bg=C["accent"] if on else C["accent_dim"])
        self.outline(button)  # the kind may have just changed (Start / Cancel)

    def link(self, parent, text, command, bg=None):
        bg = bg or C["bg"]
        f = tkfont.Font(self, font=self.f_body)
        f.configure(underline=True)
        return tk.Button(parent, text=text, command=command, font=f, fg=C["link"], bg=bg, activebackground=bg,
                         activeforeground="#ffb780", relief="flat", bd=0, padx=0, pady=0, cursor="hand2",
                         highlightthickness=1, highlightcolor=C["accent"], highlightbackground=bg)

    def check(self, parent, text, variable, command=None, bg=None):
        bg = bg or C["bg"]
        return tk.Checkbutton(parent, text=text, variable=variable, command=command, font=self.f_body, fg=C["text"],
                              bg=bg, activebackground=bg, activeforeground=C["text"], selectcolor=C["rail"],
                              highlightthickness=1, highlightcolor=C["accent"], highlightbackground=bg, anchor="w",
                              justify="left", cursor="hand2", disabledforeground=C["edge"])

    def entry(self, parent, variable):
        return tk.Entry(parent, textvariable=variable, font=self.f_mono, fg=C["text"], bg=C["rail"],
                        insertbackground=C["text"], relief="flat", highlightthickness=1,
                        highlightbackground=C["edge"], highlightcolor=C["accent"], disabledbackground=C["panel"])

    def status(self, parent, ok, text=None, bg=None):
        word, color = STATUS[ok]
        if ok is None and text and text.split()[0] in ("BUILDING", "STEP", "PREPARING", "STARTING"):
            color = C["accent"]  # under way
        return tk.Label(parent, text="■ " + (text or word), font=self.f_label, fg=color, bg=bg or C["bg"], anchor="w")

    def panel(self, parent, title=None, right=None):
        outer = tk.Frame(parent, bg=C["panel"], highlightthickness=1, highlightbackground=C["line"])
        if title:
            head = tk.Frame(outer, bg=C["panel"])
            head.pack(fill="x", padx=self.px(14), pady=(self.px(8), self.px(6)))
            self.caps(head, title, bg=C["panel"]).pack(side="left")
            if right:
                right(head).pack(side="right")
            tk.Frame(outer, bg=C["line"], height=1).pack(fill="x")
        return outer

    def heading(self, parent, title, sub=None):
        self.label(parent, up(title), self.f_h1).pack(anchor="w")
        if sub:
            self.label(parent, sub, fg=C["muted"], wrap=660).pack(anchor="w", pady=(self.px(4), 0))

    def scrolled(self, parent, bg=None):
        """A frame that scrolls when what's in it is taller than the room it has (the scrollbar shows only
        then). Returns (outer, inner): place outer, fill inner, then call inner.top() to scroll back up."""
        bg = bg or C["bg"]
        outer = tk.Frame(parent, bg=bg)
        canvas = tk.Canvas(outer, bg=bg, highlightthickness=0, bd=0)
        bar = tk.Scrollbar(outer, command=canvas.yview, bg=C["panel"], troughcolor=C["rail"], relief="flat",
                           highlightthickness=0, bd=0, width=self.px(10))
        inner = tk.Frame(canvas, bg=bg)
        window = canvas.create_window(0, 0, window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)

        def fit(event=None):
            canvas.itemconfigure(window, width=canvas.winfo_width())
            canvas.configure(scrollregion=(0, 0, 0, inner.winfo_reqheight()))
            if inner.winfo_reqheight() > canvas.winfo_height() > 1:
                if not bar.winfo_ismapped():
                    bar.pack(side="right", fill="y", before=canvas)
            elif bar.winfo_ismapped():
                bar.pack_forget()
                canvas.yview_moveto(0)

        def wheel(event):
            if not bar.winfo_ismapped():
                return
            if event.num in (4, 5):  # X11
                canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
            elif event.delta:  # Windows (120 a notch) and macOS (small steps)
                canvas.yview_scroll(-int(event.delta / 120) or (-1 if event.delta > 0 else 1), "units")

        def wheel_on(event):
            for name in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                canvas.bind_all(name, wheel)

        def wheel_off(event):
            for name in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                canvas.unbind_all(name)

        inner.bind("<Configure>", fit, add="+")
        canvas.bind("<Configure>", fit, add="+")
        outer.bind("<Enter>", wheel_on, add="+")
        outer.bind("<Leave>", wheel_off, add="+")
        inner.top = lambda: canvas.yview_moveto(0)
        return outer, inner

    def log_box(self, parent, height=8):
        frame = tk.Frame(parent, bg=C["panel"])
        text = tk.Text(frame, height=height, font=self.f_mono, fg="#c9d1d9", bg=C["panel"], relief="flat",
                       highlightthickness=0, wrap="word", padx=self.px(10), pady=self.px(6), state="disabled",
                       insertbackground=C["text"])
        bar = tk.Scrollbar(frame, command=text.yview, bg=C["panel"], troughcolor=C["rail"], relief="flat",
                           highlightthickness=0, bd=0, width=self.px(10))
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        return frame, text

    def write_log(self, text, line, limit=2000):
        text.configure(state="normal")
        text.insert("end", line + "\n")
        lines = int(text.index("end-1c").split(".")[0])
        if lines > limit:
            text.delete("1.0", "%d.0" % (lines - limit))
        text.see("end")
        text.configure(state="disabled")

    # ------------------------------------------------------------ rail, bar and navigation

    def draw_rail(self):
        r, s = self.rail, self.px
        r.delete("all")
        width, height = int(r.winfo_width()), int(r.winfo_height())
        for x, alpha in ((150, "#1a1410"), (195, "#221811"), (240, "#2b1c12")):
            r.create_polygon(s(x), height, s(x + 40), height, s(x + 40 + 140), height - s(420),
                             s(x + 140), height - s(420), fill=alpha, outline="")
        cx, cy, rad = s(34), s(44), s(15)
        r.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, outline=C["accent"], width=s(4))
        for angle in range(0, 360, 60):
            a = math.radians(angle)
            r.create_line(cx, cy, cx + math.cos(a) * rad * 0.62, cy + math.sin(a) * rad * 0.62, fill=C["accent"], width=s(2))
        r.create_oval(cx - s(4), cy - s(4), cx + s(4), cy + s(4), fill=C["rail"], outline=C["accent"], width=s(2))
        r.create_text(s(60), s(36), text="INDESTRUCTIBLE", anchor="w", font=self.f_step, fill=C["text"])
        r.create_text(s(60), s(54), text="PORT KIT SETUP", anchor="w", font=self.f_label, fill=C["accent"])
        r.create_line(0, s(84), width, s(84), fill=C["line"])
        y = s(100)
        for i, name in enumerate(STEPS):
            top, bottom = y, y + s(44)
            if self.current == i:
                r.create_rectangle(0, top, width, bottom, fill=C["active"], outline="")
                r.create_rectangle(0, top, s(3), bottom, fill=C["accent"], outline="")
            mark_color = C["ok"] if self.current is not None and i < self.current else (
                C["accent"] if i == self.current else C["edge"])
            mark = "✓" if self.current is not None and i < self.current else "%02d" % (i + 1)
            r.create_text(s(30), (top + bottom) // 2, text=mark, font=self.f_step, fill=mark_color)
            color = C["text"] if i == self.current else (C["muted"] if self.current is not None and i < self.current else C["gray"])
            r.create_text(s(56), (top + bottom) // 2, text=name.upper(), anchor="w", font=self.f_step, fill=color)
            y = bottom
        r.create_line(0, height - s(136), width, height - s(136), fill=C["line"])
        r.create_text(s(20), height - s(122), anchor="nw", width=width - s(36), font=self.f_label, fill=C["text"],
                      text="RUNNING ON %s" % {"linux": "LINUX", "windows": "WINDOWS", "macos": "MACOS"}.get(HOST, HOST.upper()))
        r.create_text(s(20), height - s(100), anchor="nw", width=width - s(36), font=self.f_small, fill=C["muted"],
                      text="Runs the kit's tools on this computer. Nothing is uploaded.\n\nUnofficial fan project.")

    def show(self, index):
        self.clear_note()
        if self.current is not None:
            self.screens[self.current].frame.pack_forget()
        self.current = index
        screen = self.screens[index]
        if not screen.built:
            screen.build()
            screen.built = True
        screen.frame.pack(fill="both", expand=True)
        for child in self.bar.winfo_children():
            child.destroy()
        left = tk.Frame(self.bar, bg=C["rail"])
        left.pack(side="left", fill="both", expand=True, padx=(self.px(36), self.px(12)))
        right = tk.Frame(self.bar, bg=C["rail"])
        right.pack(side="right", padx=(0, self.px(28)))
        screen.next_button = None
        screen.fill_bar(left, right)
        screen.shown()
        self.draw_rail()
        screen.update_next()

    def go(self, delta):
        self.show(max(0, min(len(self.screens) - 1, self.current + delta)))

    # ------------------------------------------------------------ coming back

    def resume(self):
        """Open where the user left off, then check the tools again in the background."""
        index, reason = sc.resume(self.state)
        self.show(index)
        if reason == "back":
            self.note("Welcome back", "Your project is in %s. Build more platforms, or go back to change "
                      "something." % os.path.join(self.state.get("out", ""), "ExportedProject"))
        elif reason and reason != "stopped":  # Make the project says that one itself
            self.note("Something moved since last time", reason, "warn")
        if index > sc.REQUIREMENTS:
            self.recheck()

    def recheck(self):
        unity, assetripper = self.state.get("unity", ""), self.state.get("assetripper", "")

        def work():
            results = [sc.check_python(), sc.check_pillow(), sc.check_unity(unity), sc.check_assetripper(assetripper)]
            self.later(self.rechecked, [r for r in results if r.ok is False])
        threading.Thread(target=work, daemon=True).start()

    def rechecked(self, failed):
        if not failed or self.current <= sc.REQUIREMENTS or self.busy():
            return
        if any(isinstance(w, tk.Toplevel) for w in self.winfo_children()):
            self.after(500, self.rechecked, failed)  # after the open dialog
            return
        self.save(requirements_ok=False)
        self.show(sc.REQUIREMENTS)
        self.note("Something changed since last time", "  ·  ".join(r.detail for r in failed), "warn")

    def note(self, title, text, kind="ok"):
        """A box above the screen, until the user moves to another screen."""
        self.clear_note()
        bg, edge, fg = {"ok": (C["done_bg"], C["done_line"], C["ok"]),
                        "warn": (C["keep_bg"], C["accent"], C["accent"])}[kind]
        box = self.note_box = tk.Frame(self.content, bg=bg, highlightthickness=1, highlightbackground=edge)
        box.pack(side="top", fill="x", pady=(0, self.px(14)), before=self.screens[self.current].frame)
        self.label(box, up(title), self.f_h2, fg, bg=bg).pack(anchor="w", padx=self.px(14), pady=(self.px(8), 0))
        self.label(box, text, self.f_small, C["muted"], wrap=680, bg=bg).pack(
            anchor="w", padx=self.px(14), pady=(self.px(2), self.px(8)))

    def clear_note(self):
        if self.note_box is not None:
            self.note_box.destroy()
            self.note_box = None


class Dialog(tk.Toplevel):
    """A small modal window in the assistant's style."""

    def __init__(self, app, title, body, buttons, mono=None, extra=None):
        tk.Toplevel.__init__(self, app, bg=C["rail"], highlightthickness=1, highlightbackground=C["edge"])
        self.app, self.result, self.buttons = app, None, {}
        self.title(title.title())
        self.transient(app)
        tk.Frame(self, bg=C["accent"], height=app.px(4)).pack(fill="x")
        inner = tk.Frame(self, bg=C["rail"])
        inner.pack(fill="both", expand=True, padx=app.px(24), pady=app.px(18))
        app.label(inner, up(title), app.f_h1, bg=C["rail"]).pack(anchor="w")
        if body:
            app.label(inner, body, fg=C["muted"], wrap=560, bg=C["rail"]).pack(anchor="w", pady=(app.px(8), 0))
        if mono:
            box = tk.Text(inner, height=min(8, mono.count("\n") + 3), width=72, font=app.f_mono, fg=C["text"],
                          bg=C["panel"], relief="flat", wrap="word", padx=app.px(10), pady=app.px(8),
                          highlightthickness=1, highlightbackground=C["line"])
            box.insert("1.0", mono)
            box.configure(state="disabled")
            box.pack(fill="x", pady=(app.px(12), 0))
        if extra:
            extra(inner)
        row = tk.Frame(inner, bg=C["rail"])
        row.pack(anchor="e", pady=(app.px(18), 0))
        first = None
        for text, value, kind in buttons:
            b = self.buttons[value] = app.button(row, text, lambda v=value: self.finish(v), kind, small=True,
                                                 bg=C["rail"])
            b.pack(side="left", padx=(app.px(8), 0))
            first = first or b
        self.bind("<Escape>", lambda e: self.finish(None))
        self.protocol("WM_DELETE_WINDOW", lambda: self.finish(None))
        self.update_idletasks()
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_width()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_height()) // 3
        self.geometry("+%d+%d" % (max(0, x), max(0, y)))
        self.grab_set()
        (first or self).focus_set()

    def finish(self, value):
        self.result = value
        self.grab_release()
        self.destroy()

    @classmethod
    def ask(cls, app, title, body, yes, mono=None):
        d = cls(app, title, body, [("Cancel", False, "ghost"), (yes, True, "primary")], mono)
        app.wait_window(d)
        return bool(d.result)

    @classmethod
    def tell(cls, app, title, body, mono=None, copy=False):
        buttons = [("Close", None, "primary")]
        if copy and mono:
            buttons.insert(0, ("Copy", "copy", "ghost"))
        while True:
            d = cls(app, title, body, buttons, mono)
            app.wait_window(d)
            if d.result != "copy":
                return
            app.clipboard_clear()
            app.clipboard_append(mono)
            return

    @classmethod
    def ios_notice(cls, app, on=False):
        """The notice that turns iOS on (proposal 4.1). The box says what the user decides, not that the kit
        allows anything."""
        agreed = tk.BooleanVar(value=on)
        d = None

        def extra(inner):
            for mark, color, text in (
                    ("✕", C["gray"], "The kit doesn't include or download the SDK. You install it yourself, once, "
                                     "with xtool setup."),
                    ("✕", C["gray"], "This setup never asks for your Apple account or its password: you sign in "
                                     "inside xtool."),
                    ("i", C["info"], "The app is signed with your account, for your own iPhone. With a free "
                                     "account it runs for 7 days, and at most 3 such apps can be installed at "
                                     "once.")):
                tk.Frame(inner, bg=C["line"], height=1).pack(fill="x", pady=(app.px(8), 0))
                line = tk.Frame(inner, bg=C["rail"])
                line.pack(fill="x", pady=(app.px(6), 0))
                app.label(line, mark, app.f_bold, color, bg=C["rail"], width=2).pack(side="left", anchor="n")
                app.label(line, text, app.f_small, C["text"], wrap=520, bg=C["rail"]).pack(side="left")
            tk.Frame(inner, bg=C["line"], height=1).pack(fill="x", pady=(app.px(8), app.px(10)))
            box = app.check(inner, "I've read this. Whether to build for iOS here is my decision, and I'm "
                            "responsible for following the terms I accepted with Apple.", agreed,
                            lambda: app.enable(d.buttons.get(True), agreed.get()), bg=C["rail"])
            box.configure(wraplength=app.px(540))
            box.pack(anchor="w")
            app.label(inner, "Saved on this computer only. You can turn iOS off again.", app.f_small, C["muted"],
                      bg=C["rail"]).pack(anchor="w", pady=(app.px(10), 0))

        d = cls(app, "Building for iOS on this computer", "Building for iOS here uses Apple's iOS SDK outside a "
                "Mac. Apple's Xcode and SDK agreement may limit the SDK to Apple computers.",
                [("Cancel", False, "ghost"), ("Keep iOS on" if on else "Turn on iOS", True, "primary")], extra=extra)
        app.enable(d.buttons[True], agreed.get())
        app.wait_window(d)
        return bool(d.result) and agreed.get()


class Screen:
    def __init__(self, app):
        self.app = app
        self.frame = tk.Frame(app.content, bg=C["bg"])
        self.built = False
        self.next_button = None

    def build(self):
        pass

    def shown(self):
        pass

    def ready(self):
        return True

    def update_next(self):
        self.app.enable(self.next_button, self.ready())

    def standard_bar(self, left, right, back=True, next_text="Next"):
        a = self.app
        b = a.button(right, "Back", lambda: a.go(-1))
        b.pack(side="left", padx=(0, a.px(10)))
        a.enable(b, back)
        self.next_button = a.button(right, next_text, self.next, "primary")
        self.next_button.pack(side="left")

    def next(self):
        if self.ready():
            self.app.go(1)

    def fill_bar(self, left, right):
        self.standard_bar(left, right)

    def show_command(self, title, command):
        Dialog.tell(self.app, title, "The assistant runs this command. You can run it yourself in a terminal "
                    "instead.", sc.command_text(command), copy=True)


# ---------------------------------------------------------------- 1 · Welcome

class Welcome(Screen):
    def build(self):
        a, f = self.app, self.frame
        a.label(f, "REBUILD IT FROM YOUR OWN COPY", a.f_hero).pack(anchor="w")
        a.label(f, "This assistant runs the kit's tools for you. It exports your copy of Indestructible 3.0.1 for "
                "iOS, applies the port and builds it for the platforms you choose. Everything happens on this "
                "computer.", fg=C["muted"], wrap=680).pack(anchor="w", pady=(a.px(6), a.px(16)))
        cols = tk.Frame(f, bg=C["bg"])
        cols.pack(fill="x")
        for column, (title, mark, color, items) in enumerate((
                ("What it does", "✓", C["ok"], ["Checks your copy and the tools you need", "Makes a Unity 6 project from your copy",
                                               "Builds it for the platforms you choose", "Shows every command it runs"]),
                ("What it never does", "✕", C["gray"], ["Download, find or decrypt the game", "Install Unity or other programs for you",
                                                      "Upload, share or sell anything it makes", "Send data anywhere"]))):
            col = tk.Frame(cols, bg=C["bg"])
            col.grid(row=0, column=column, sticky="nw", padx=(0, a.px(32)))
            a.caps(col, title).pack(anchor="w", pady=(0, a.px(4)))
            for item in items:
                tk.Frame(col, bg=C["line"], height=1, width=a.px(320)).pack(fill="x")
                row = tk.Frame(col, bg=C["bg"])
                row.pack(fill="x", pady=a.px(5))
                a.label(row, mark, a.f_bold, color).pack(side="left", padx=(0, a.px(8)))
                a.label(row, item).pack(side="left")
        note = tk.Frame(f, bg=C["bg"])
        note.pack(fill="x", pady=(a.px(16), 0))
        a.label(note, "An independent, unofficial fan project, not affiliated with or endorsed by Glu Mobile or "
                "Electronic Arts. The kit contains no part of the game: you provide your own, lawfully obtained copy.",
                a.f_small, C["muted"], wrap=680).pack(anchor="w")
        a.link(note, "Read the legal notes", lambda: doc("LEGAL.md")).pack(anchor="w", pady=(a.px(2), 0))
        tk.Frame(f, bg=C["line"], height=1).pack(fill="x", pady=(a.px(14), a.px(10)))
        agreed = a.state.get("agreed", False)
        self.own = tk.BooleanVar(value=agreed)
        self.keep = tk.BooleanVar(value=agreed)
        a.check(f, "I own this copy of Indestructible and obtained it lawfully.", self.own, self.update_next).pack(anchor="w")
        a.check(f, "I will keep what this makes on my own devices and won't share it.", self.keep,
                self.update_next).pack(anchor="w", pady=(a.px(4), 0))

    def ready(self):
        return self.own.get() and self.keep.get()

    def fill_bar(self, left, right):
        self.app.link(left, "Documentation", lambda: doc("docs/BUILDING.md"), bg=C["rail"]).pack(side="left")
        self.standard_bar(left, right, back=False)

    def next(self):
        if self.ready():
            self.app.save(agreed=True)
            self.app.go(1)


# ---------------------------------------------------------------- 2 · Requirements

class Requirements(Screen):
    def build(self):
        a, f = self.app, self.frame
        a.heading(f, "Check what you need", "The kit needs these tools on this computer. Nothing is installed for "
                  "you: install what is missing, then check again.")
        self.unity = tk.StringVar(value=a.state.get("unity") or sc.find_unity())
        self.assetripper = tk.StringVar(value=a.state.get("assetripper", ""))
        self.results = {}
        self.table = a.panel(f, "Requirement", lambda p: a.caps(p, "Status", bg=C["panel"]))
        self.table.pack(fill="x", pady=(a.px(14), 0))
        self.rows = tk.Frame(self.table, bg=C["panel"])
        self.rows.pack(fill="x")
        foot = tk.Frame(f, bg=C["bg"])
        foot.pack(fill="x", pady=(a.px(10), 0))
        a.label(foot, "Get AssetRipper %s from its official release page, check its archive here, then unpack it. "
                "Another version won't match the recipes." % sc.ASSETRIPPER_VERSION, a.f_small, C["muted"],
                wrap=560).pack(side="left")
        a.link(foot, "Official release page", lambda: webbrowser.open(sc.ASSETRIPPER_RELEASE)).pack(side="right")
        self.checking = False

    def shown(self):
        self.run_checks()

    def run_checks(self):
        if self.checking:
            return
        self.checking = True
        self.draw({"busy": True})
        unity, assetripper = self.unity.get().strip(), self.assetripper.get().strip()

        def work():
            results = {
                "python": sc.check_python(),
                "pillow": sc.check_pillow(),
                "unity": sc.check_unity(unity),
                "assetripper": sc.check_assetripper(assetripper),
                "space": sc.check_space(self.app.state.get("out") or "~"),
            }
            modules = sc.installed_modules(unity) if results["unity"].ok is not False else set()
            self.app.later(self.checked, results, modules)
        threading.Thread(target=work, daemon=True).start()

    def checked(self, results, modules):
        self.checking = False
        self.results = results
        self.app.modules = modules
        archive_ok = (self.app.state.get("archive_for") == self.assetripper.get().strip() and
                      results["assetripper"].ok)
        results["archive"] = (sc.Check(True, self.app.state.get("archive_name", "Checked"))
                              if archive_ok else sc.Check(False, "Not checked yet. Choose the archive you downloaded "
                                                          "to compare its SHA-256 with the release's.", "archive"))
        self.draw(results)
        self.update_next()
        if not self.ready():
            self.app.save(requirements_ok=False)

    def draw(self, results):
        a = self.app
        for child in self.rows.winfo_children():
            child.destroy()
        busy = results.get("busy")

        def row(name, detail, check, actions=()):
            line = tk.Frame(self.rows, bg=C["panel"])
            line.pack(fill="x", padx=a.px(14), pady=a.px(6))
            line.columnconfigure(0, minsize=a.px(170))
            line.columnconfigure(1, weight=1)
            line.columnconfigure(2, minsize=a.px(150))
            a.label(line, name, a.f_bold, bg=C["panel"]).grid(row=0, column=0, sticky="nw")
            box = tk.Frame(line, bg=C["panel"])
            box.grid(row=0, column=1, sticky="ew", padx=(a.px(8), a.px(8)))
            if isinstance(detail, tk.StringVar):
                a.entry(box, detail).pack(fill="x")
                text = check.detail if check is not None and check.ok is not True else ""
                if text:
                    a.label(box, text, a.f_small, C["muted"], wrap=400, bg=C["panel"]).pack(anchor="w", pady=(a.px(2), 0))
            else:
                a.label(box, detail, a.f_small, C["muted"], wrap=400, bg=C["panel"]).pack(anchor="w")
            side = tk.Frame(line, bg=C["panel"])
            side.grid(row=0, column=2, sticky="nw")
            if busy:
                a.status(side, None, "CHECKING", bg=C["panel"]).pack(anchor="w")
            elif check is not None:
                a.status(side, check.ok, bg=C["panel"]).pack(anchor="w")
            for text, command in actions:
                a.button(side, text, command, small=True, bg=C["panel"]).pack(anchor="w", pady=(a.px(4), 0))
            tk.Frame(self.rows, bg=C["line"], height=1).pack(fill="x")

        r = results if not busy else {}
        python, pillow = r.get("python"), r.get("pillow")
        row("Python", python.detail if python else "", python)
        # Just what's wrong: the command, which can be long on Windows, is under How to install.
        row("Pillow", pillow.detail if pillow else "", pillow,
            [] if not pillow or pillow.ok else [("How to install", lambda: Dialog.tell(
                a, "Install Pillow", pillow.how or "Run this in a terminal, then press Check again.", pillow.fix,
                copy=True))])
        row("Unity %s" % sc.UNITY_VERSION, self.unity, r.get("unity"), [("Choose…", self.choose_unity)])
        modules = getattr(a, "modules", set())
        names = ", ".join(p["name"] for k, p in sc.PLATFORMS.items() if k in modules) or "None found yet"
        row("Build modules", names if not busy else "", None if busy else sc.Check(bool(modules), names))
        ar = r.get("assetripper")
        actions = [("Choose…", self.choose_assetripper)]
        if ar is not None and ar.fix == "make-executable":
            actions.append(("Make it runnable", self.make_runnable))
        row("AssetRipper %s" % sc.ASSETRIPPER_VERSION, self.assetripper, ar, actions)
        archive = r.get("archive")
        row("AssetRipper archive", archive.detail if archive else "", archive, [("Check archive…", self.check_archive)])
        space = r.get("space")
        row("Disk space", space.detail if space else "", space)
        again = tk.Frame(self.rows, bg=C["panel"])
        again.pack(fill="x", padx=a.px(14), pady=a.px(8))
        a.button(again, "Check again", self.run_checks, small=True, bg=C["panel"]).pack(side="right")

    def choose_unity(self):
        types = [("Unity", "Unity.exe")] if HOST == "windows" else []
        path = filedialog.askopenfilename(parent=self.app, title="Unity %s editor" % sc.UNITY_VERSION,
                                          initialdir=os.path.dirname(self.unity.get()) or os.path.expanduser("~"),
                                          filetypes=types + [("All files", "*")])
        if path:
            self.unity.set(os.path.normpath(path))
            self.app.save(unity=self.unity.get())
            self.run_checks()

    def choose_assetripper(self):
        name = sc.assetripper_name()
        path = filedialog.askopenfilename(parent=self.app, title="%s from AssetRipper %s" % (name, sc.ASSETRIPPER_VERSION),
                                          initialdir=os.path.dirname(self.assetripper.get()) or os.path.expanduser("~"),
                                          filetypes=[("AssetRipper", name), ("All files", "*")])
        if path:
            self.assetripper.set(os.path.normpath(path))
            self.app.save(assetripper=self.assetripper.get())
            self.run_checks()

    def make_runnable(self):
        try:
            sc.make_executable(self.assetripper.get().strip())
        except OSError as e:
            Dialog.tell(self.app, "Couldn't change it", str(e))
        self.run_checks()

    def check_archive(self):
        path = filedialog.askopenfilename(parent=self.app, title="The AssetRipper archive you downloaded",
                                          initialdir=os.path.expanduser("~"),
                                          filetypes=[("AssetRipper archive", "*.zip *.tar.xz"), ("All files", "*")])
        if not path:
            return
        self.draw(dict(self.results, archive=sc.Check(None, "Checking %s…" % os.path.basename(path))))

        def work():
            result = sc.check_archive(path)
            self.app.later(self.archive_checked, result)
        threading.Thread(target=work, daemon=True).start()

    def archive_checked(self, result):
        if result.ok:
            self.app.save(archive_for=self.assetripper.get().strip(), archive_name=result.detail)
        self.results["archive"] = result
        self.draw(self.results)
        self.update_next()

    def ready(self):
        r = self.results
        need = ("python", "pillow", "unity", "assetripper", "archive")
        return not self.checking and all(k in r and r[k].ok is not False for k in need)

    def fill_bar(self, left, right):
        self.hint = self.app.label(left, "", fg=C["muted"], bg=C["rail"])
        self.hint.pack(side="left")
        self.standard_bar(left, right)

    def update_next(self):
        Screen.update_next(self)
        if getattr(self, "hint", None) and self.hint.winfo_exists():
            missing = [k for k in ("python", "pillow", "unity", "assetripper", "archive")
                       if k in self.results and self.results[k].ok is False]
            names = {"python": "Python", "pillow": "Pillow", "unity": "Unity", "assetripper": "AssetRipper",
                     "archive": "the AssetRipper archive check"}
            self.hint.configure(text=("Still needed: " + ", ".join(names[k] for k in missing)) if missing else "")

    def next(self):
        if self.ready():
            self.app.save(unity=self.unity.get().strip(), assetripper=self.assetripper.get().strip(),
                          requirements_ok=True)
            self.app.go(1)


# ---------------------------------------------------------------- 3 · Your copy

class YourCopy(Screen):
    def build(self):
        a, f = self.app, self.frame
        a.heading(f, "Your copy", "Choose your copy of the game and a new folder for the project.")
        self.game = tk.StringVar(value=a.state.get("game", ""))
        default_out = os.path.join(os.path.expanduser("~"), "indestructible-port")
        if HOST == "windows":
            default_out = os.path.join(os.path.splitdrive(os.path.expanduser("~"))[0] + os.sep, "indestructible-port")
        self.out = tk.StringVar(value=a.state.get("out", default_out))
        self.game_result, self.out_result = None, None

        a.caps(f, "Your copy of the game", C["text"]).pack(anchor="w", pady=(a.px(16), a.px(4)))
        row = tk.Frame(f, bg=C["bg"])
        row.pack(fill="x")
        a.entry(row, self.game).pack(side="left", fill="x", expand=True, ipady=a.px(6))
        a.button(row, "File…", self.choose_ipa, small=True).pack(side="left", padx=(a.px(8), 0))
        a.button(row, "Folder…", self.choose_folder, small=True).pack(side="left", padx=(a.px(6), 0))
        a.label(f, "The .ipa file, or the folder it unpacks to.", a.f_small, C["muted"]).pack(anchor="w", pady=(a.px(3), 0))
        self.game_box = tk.Frame(f, bg=C["bg"])
        self.game_box.pack(fill="x", pady=(a.px(8), 0))

        a.caps(f, "New folder for the project", C["text"]).pack(anchor="w", pady=(a.px(18), a.px(4)))
        row = tk.Frame(f, bg=C["bg"])
        row.pack(fill="x")
        a.entry(row, self.out).pack(side="left", fill="x", expand=True, ipady=a.px(6))
        a.button(row, "Choose…", self.choose_out, small=True).pack(side="left", padx=(a.px(8), 0))
        self.out_hint = a.label(f, "", a.f_small, C["muted"], wrap=680)
        self.out_hint.pack(anchor="w", pady=(a.px(3), 0))
        a.label(f, "The project and its builds contain the game. They stay in this folder, on this computer.",
                a.f_small, C["muted"]).pack(anchor="w", side="bottom")
        self.game.trace_add("write", lambda *x: self.after_change())
        self.out.trace_add("write", lambda *x: self.after_change())
        self.pending = None

    def shown(self):
        self.validate()

    def after_change(self):
        if self.pending:
            self.app.after_cancel(self.pending)
        self.pending = self.app.after(400, self.validate)

    def validate(self):
        self.pending = None
        game, out = self.game.get().strip(), self.out.get().strip()

        def work():
            g = sc.check_game(game)
            o = sc.check_out(out, game=game)
            self.app.later(self.validated, g, o)
        threading.Thread(target=work, daemon=True).start()

    def validated(self, g, o):
        a = self.app
        self.game_result, self.out_result = g, o
        for child in self.game_box.winfo_children():
            child.destroy()
        if g.ok:
            box = tk.Frame(self.game_box, bg=C["done_bg"], highlightthickness=1, highlightbackground=C["done_line"])
            box.pack(fill="x")
            a.label(box, "✓  INDESTRUCTIBLE %s FOUND" % g.version, a.f_h2, C["ok"], bg=C["done_bg"]).pack(
                anchor="w", padx=a.px(14), pady=(a.px(8), 0))
            a.label(box, "Bundle %s · the version the recipes were made for. Only the app's data folder is used; "
                    "the game's executable is left out." % g.bundle, a.f_small, C["muted"], wrap=640,
                    bg=C["done_bg"]).pack(anchor="w", padx=a.px(14), pady=(a.px(2), a.px(8)))
        elif self.game.get().strip():
            a.status(self.game_box, False, g.detail.upper()[:70]).pack(anchor="w")
            if g.fix:
                a.label(self.game_box, g.fix, a.f_small, C["muted"]).pack(anchor="w")
        text = "Must be new or empty. The project will be in ExportedProject inside it."
        if o.ok is not True and self.out.get().strip():
            text = o.detail + (". " + o.fix if o.fix else "")
        self.out_hint.configure(text=text, fg=C["warn"] if o.ok is False else (C["info"] if o.ok is None else C["muted"]))
        self.update_next()

    def ready(self):
        return bool(self.game_result and self.game_result.ok and self.out_result and self.out_result.ok is not False)

    def choose_ipa(self):
        path = filedialog.askopenfilename(parent=self.app, title="Your copy of Indestructible 3.0.1",
                                          initialdir=os.path.dirname(self.game.get()) or os.path.expanduser("~"),
                                          filetypes=[("iOS app", "*.ipa"), ("All files", "*")])
        if path:
            self.game.set(os.path.normpath(path))

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.app, title="The folder your .ipa unpacks to",
                                       initialdir=self.game.get() or os.path.expanduser("~"))
        if path:
            self.game.set(os.path.normpath(path))

    def choose_out(self):
        path = filedialog.askdirectory(parent=self.app, title="A new or empty folder for the project",
                                       initialdir=os.path.dirname(self.out.get()) or os.path.expanduser("~"))
        if path:
            self.out.set(os.path.normpath(path))

    def command(self):
        s = self.app.state
        return sc.port_command(self.game.get().strip(), s.get("assetripper", ""), os.path.abspath(
            os.path.expanduser(self.out.get().strip())), s.get("unity", ""))

    def fill_bar(self, left, right):
        self.app.link(left, "Show command", lambda: self.show_command("Make the project", self.command()),
                      bg=C["rail"]).pack(side="left")
        self.standard_bar(left, right)

    def next(self):
        if self.ready():
            out = os.path.abspath(os.path.expanduser(self.out.get().strip()))
            if self.app.state.get("out") != out:
                self.app.save(project_done=False)
            self.app.save(game=self.game.get().strip(), out=out)
            self.app.go(1)


# ---------------------------------------------------------------- 4 · Make the project

class MakeProject(Screen):
    def build(self):
        a, f = self.app, self.frame
        a.heading(f, "Making the project", "This takes a few minutes, and the Unity step at the end can take much "
                  "longer the first time. You can leave it running.")
        self.notice = a.label(f, "", a.f_small, C["muted"], wrap=680)
        self.notice.pack(anchor="w", pady=(a.px(10), 0))
        body = tk.Frame(f, bg=C["bg"])
        body.pack(fill="both", expand=True, pady=(a.px(12), 0))
        steps = a.panel(body, "Steps")
        steps.pack(side="left", fill="y")
        self.step_rows = []
        for i, title in enumerate(sc.PORT_STEPS):
            row = tk.Frame(steps, bg=C["panel"])
            row.pack(fill="x", padx=a.px(12), pady=a.px(1))
            mark = a.label(row, "%02d" % (i + 1), a.f_label, C["edge"], bg=C["panel"], width=3)
            mark.pack(side="left")
            name = a.label(row, title.replace(" (a minute or two)", ""), a.f_small, C["gray"], bg=C["panel"])
            name.pack(side="left")
            self.step_rows.append((mark, name))
        logs = a.panel(body, "Log", lambda p: a.link(p, "Open full log", self.open_log, bg=C["panel"]))
        logs.pack(side="left", fill="both", expand=True, padx=(a.px(14), 0))
        box, self.log = a.log_box(logs)
        box.pack(fill="both", expand=True)
        self.runner, self.started, self.current, self.log_path, self.result = None, None, -1, "", None
        self.emptying = False

    def shown(self):
        if self.runner is None and not self.emptying:
            self.reset()

    def reset(self):
        out = self.app.state.get("out", "")
        done = self.app.state.get("project_done") and os.path.isdir(self.project())
        ours, others = sc.leftovers(out) if not done else ([], [])
        self.result = "done" if done else ("stopped" if ours or others else None)
        self.current = len(sc.PORT_STEPS) if done else -1
        self.paint()
        if done:
            text, color = "The project is already made in %s." % self.project(), C["muted"]
        elif others:
            text, color = ("%s isn't empty, and it has files the tools didn't make (%s). Go back and choose a new "
                           "folder." % (out, ", ".join(others[:3]) + (", …" if len(others) > 3 else ""))), C["warn"]
        elif ours:
            text, color = ("Last time this stopped before the end, and %s still has what it made. Start again "
                           "empties it first; you'll be asked." % out), C["warn"]
        else:
            text, color = ("Before you start: close your web browser, or at least don't browse, during the minute "
                           "the export takes. AssetRipper runs a small web server on this computer while it "
                           "exports. Unity must be closed."), C["warn"]
        self.notice.configure(text=text, fg=color)
        if getattr(self, "step_label", None) and self.step_label.winfo_exists():
            self.refresh_bar()

    def project(self):
        return os.path.join(self.app.state.get("out", ""), "ExportedProject")

    def command(self):
        """From what Your copy saved, so it works when the assistant reopens on this screen."""
        s = self.app.state
        return sc.port_command(s.get("game", ""), s.get("assetripper", ""), s.get("out", ""), s.get("unity", ""))

    def paint(self):
        a = self.app
        for i, (mark, name) in enumerate(self.step_rows):
            if i < self.current or self.result == "done":
                mark.configure(text="✓", fg=C["ok"])
                name.configure(fg=C["muted"])
            elif i == self.current:
                mark.configure(text="■", fg=C["warn"] if self.result == "failed" else C["accent"])
                name.configure(fg=C["text"])
            else:
                mark.configure(text="%02d" % (i + 1), fg=C["edge"])
                name.configure(fg=C["gray"])
        if getattr(self, "progress", None) and self.progress.winfo_exists():
            self.draw_progress()
        a.draw_rail()

    def fill_bar(self, left, right):
        a = self.app
        top = tk.Frame(left, bg=C["rail"])
        top.pack(fill="x", pady=(a.px(14), a.px(6)))
        self.step_label = a.label(top, "", a.f_step, bg=C["rail"])
        self.step_label.pack(side="left")
        self.clock = a.label(top, "", a.f_small, C["muted"], bg=C["rail"])
        self.clock.pack(side="right")
        a.link(top, "Show command", lambda: self.show_command("Make the project", self.command()),
               bg=C["rail"]).pack(side="right", padx=(0, a.px(12)))
        self.progress = tk.Canvas(left, height=a.px(10), bg=C["rail"], highlightthickness=0)
        self.progress.pack(fill="x")
        self.progress.bind("<Configure>", lambda e: self.draw_progress())
        self.back = a.button(right, "Back", lambda: a.go(-1))
        self.back.pack(side="left", padx=(0, a.px(10)))
        self.action = a.button(right, "Start", self.start, "primary")
        self.action.pack(side="left", padx=(0, a.px(10)))
        self.next_button = a.button(right, "Next", self.next, "primary")
        self.next_button.pack(side="left")
        self.refresh_bar()

    def draw_progress(self):
        c = self.progress
        c.delete("all")
        width, n, gap = int(c.winfo_width()), len(sc.PORT_STEPS), self.app.px(3)
        size = (width - gap * (n - 1)) / n
        for i in range(n):
            done = i < self.current or self.result == "done"
            color = C["accent"] if done else ("#7a4a2a" if i == self.current else C["active"])
            x = i * (size + gap)
            c.create_rectangle(x, 0, x + size, self.app.px(10), fill=color, outline="")

    def refresh_bar(self):
        a = self.app
        running = self.runner is not None and self.runner.process.poll() is None
        if self.emptying:
            self.step_label.configure(text="EMPTYING THE FOLDER", fg=C["text"])
        elif self.result == "done":
            self.step_label.configure(text="PROJECT READY", fg=C["ok"])
        elif self.result == "stopped":
            self.step_label.configure(text="STOPPED LAST TIME", fg=C["warn"])
        elif self.result == "failed":
            self.step_label.configure(text="STOPPED AT STEP %d" % (self.current + 1), fg=C["warn"])
        elif running and self.current >= 0:
            self.step_label.configure(text="STEP %d OF %d" % (self.current + 1, len(sc.PORT_STEPS)), fg=C["text"])
        else:
            self.step_label.configure(text="READY TO START", fg=C["text"])
        again = self.result in ("failed", "stopped")
        self.action.configure(text="CANCEL" if running else ("START AGAIN" if again else "START"),
                              command=self.cancel if running else self.start)
        self.action.kind = "ghost" if running else "primary"
        a.enable(self.action, running or (self.result != "done" and not self.emptying))
        if running:
            self.action.configure(bg=C["rail"], fg=C["text"])
        a.enable(self.back, not running and not self.emptying)
        self.update_next()
        if self.result == "done":
            self.action.pack_forget()

    def ready(self):
        return self.result == "done"

    def start(self):
        a = self.app
        out = a.state.get("out", "")
        ours, others = sc.leftovers(out)
        if others:
            Dialog.tell(a, "Choose a new folder", "%s has files the tools didn't make, so the assistant won't empty "
                        "it. Go back and choose a new or empty folder." % out, "\n".join(others[:12]))
            return
        if ours:
            lock = os.path.join(self.project(), "Temp", "UnityLockfile")
            if not Dialog.ask(a, "Empty the folder and start again?", "These are what the tools made last time, "
                              "unfinished. The assistant deletes them from %s, then starts again. %sDon't browse "
                              "the web during the minute the export takes." % (out, "Close Unity first if it has "
                              "this project open. " if os.path.exists(lock) else ""), "Empty and start",
                              mono="\n".join(ours)):
                return
            self.emptying = True
            self.notice.configure(text="Emptying %s…" % out, fg=C["muted"])
            self.refresh_bar()

            def work():
                try:
                    sc.empty_leftovers(out)
                    self.app.later(self.emptied, None)
                except OSError as e:
                    self.app.later(self.emptied, e)
            threading.Thread(target=work, daemon=True).start()
            return
        if not Dialog.ask(a, "Start making the project?", "Don't browse the web during the minute the export takes, "
                          "and keep Unity closed.", "Start"):
            return
        self.launch()

    def emptied(self, error):
        self.emptying = False
        if error is not None:
            Dialog.tell(self.app, "Couldn't empty the folder", str(error))
            self.reset()
            return
        self.result = None
        self.launch()

    def launch(self):
        a = self.app
        check = sc.check_out(a.state.get("out", ""), game=a.state.get("game", ""))
        if check.ok is False:
            Dialog.tell(a, "Choose a new folder", "%s. The tools need a new or empty folder each time: go back and "
                        "choose another one." % check.detail)
            self.reset()
            return
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.log_path = sc.new_log(os.path.join(a.state_dir, "logs"), "port")
        self.current, self.result, self.started = -1, None, time.time()
        a.save(project_done=False)
        command = self.command()
        a.write_log(self.log, "$ " + sc.command_text(command))
        try:
            self.runner = Runner(a, command, self.log_path, self.line, self.finished)
        except OSError as e:
            sc.note_in_log(self.log_path, "Couldn't start %s: %s" % (sc.command_text(command), e))
            Dialog.tell(a, "Couldn't start", "%s\n\nLog: %s" % (e, self.log_path))
            return
        self.notice.configure(text="Exporting soon: don't browse the web until the export step is done.", fg=C["warn"])
        self.paint()
        self.refresh_bar()
        self.tick()

    def tick(self):
        if self.runner is None or self.runner.process.poll() is not None or not self.clock.winfo_exists():
            return
        elapsed = int(time.time() - self.started)
        self.clock.configure(text="%02d:%02d elapsed" % (elapsed // 60, elapsed % 60))
        self.app.after(1000, self.tick)

    def line(self, text):
        self.app.write_log(self.log, text)
        step = sc.step_of(text)
        if step is not None:
            self.current = step
            if step >= 2:
                self.notice.configure(text="Done with the export. You can browse again.", fg=C["muted"])
            self.paint()
            self.refresh_bar()

    def finished(self, code):
        cancelled = self.runner.cancelled
        project_ok = code == 0 and os.path.isdir(os.path.join(self.project(), "Assets"))
        self.result = "done" if project_ok else "failed"
        self.app.save(project_done=project_ok)
        self.app.write_log(self.log, "" if project_ok else ("Cancelled." if cancelled else "Stopped (exit code %d)." % code))
        self.app.write_log(self.log, "Log saved to %s" % self.log_path)
        if not project_ok:
            self.notice.configure(text="It stopped. The log says why; docs/TROUBLESHOOTING.md lists the usual causes. "
                                  "Start again empties the folder first; you'll be asked.",
                                  fg=C["warn"])
            if not cancelled and not getattr(self, "help_link", None):
                self.help_link = self.app.link(self.frame, "Troubleshooting", lambda: doc("docs/TROUBLESHOOTING.md"))
                self.help_link.pack(anchor="w")
        else:
            self.notice.configure(text="The project is ready in %s." % self.project(), fg=C["ok"])
        self.paint()
        if self.step_label.winfo_exists():
            self.refresh_bar()

    def cancel(self):
        if Dialog.ask(self.app, "Cancel?", "This stops the tools. What they made so far stays in the folder, "
                      "unfinished, until you start again.", "Stop"):
            self.runner.cancel()

    def open_log(self):
        if self.log_path and os.path.isfile(self.log_path):
            open_path(self.log_path)


# ---------------------------------------------------------------- 5 · Build

class Build(Screen):
    """Step 5. Two views: the platforms (and the builds' progress), and iOS's options when iOS is chosen."""

    IOS_NEEDS = ("bundle", "module", "sdk", "clang", "xtool", "builds", "account")
    BUNDLE_HINT = "Your own, such as com.yourname.indestructible: xtool signs the app under it."

    def build(self):
        a = self.app
        self.mode = "table"
        f = self.main = tk.Frame(self.frame, bg=C["bg"])
        f.pack(fill="both", expand=True)
        a.heading(f, "Choose what to build", "This computer's platform is selected. You can also build for another "
                  "device of yours. The first build for each platform re-imports the project and takes a while.")
        self.table = a.panel(f, "Platform")
        self.table.pack(fill="x", pady=(a.px(12), 0))
        self.rows = tk.Frame(self.table, bg=C["panel"])
        self.rows.pack(fill="x")
        where = tk.Frame(f, bg=C["bg"])
        where.pack(fill="x", pady=(a.px(10), 0))
        a.caps(where, "Builds go to", C["text"]).pack(side="left")
        self.builds = tk.StringVar(value=a.state.get("builds", ""))
        a.entry(where, self.builds).pack(side="left", fill="x", expand=True, padx=a.px(10), ipady=a.px(4))
        a.button(where, "Choose…", self.choose_builds, small=True).pack(side="left")
        box, self.log = a.log_box(f, height=5)
        box.pack(fill="both", expand=True, pady=(a.px(10), 0))
        a.write_log(self.log, "Unity's output appears here while it builds.")
        self.chosen = {}
        self.state_of = {}
        self.runner, self.queue, self.log_path, self.tail_at = None, [], "", 0
        self.made, self.logs = {}, {}
        self.ios_view, self.ios_results, self.ios_values, self.ios_pending = None, {}, None, None

    def shown(self):
        a = self.app
        if not self.builds.get():
            self.builds.set(os.path.join(a.state.get("out", ""), "builds"))
        if self.mode == "ios":
            self.ios_check()
        elif self.runner is None:
            self.draw()

    def builds_folder(self):
        return os.path.abspath(os.path.expanduser(self.builds.get().strip()))

    # ------------------------------------------------------------ the platforms

    def draw(self):
        a = self.app
        for child in self.rows.winfo_children():
            child.destroy()
        modules = getattr(a, "modules", None)
        if modules is None:
            modules = a.modules = sc.installed_modules(a.state.get("unity", ""))
        mine = sc.default_targets()
        saved = a.state.get("targets")
        order = mine + [k for k in sc.PLATFORMS if k not in mine]
        status_color = {"Tested": C["ok"], "Partly tested": C["warn"], "Experimental": C["info"], "Not verified": C["gray"]}
        for key in order:
            p = sc.PLATFORMS[key]
            if key not in self.chosen:
                self.chosen[key] = tk.BooleanVar(value=(key in saved) if saved else key in mine)
            available = key in modules
            if not available:
                self.chosen[key].set(False)
            bg = C["active"] if key in mine else C["panel"]
            row = self.grid_row(bg)
            box = a.check(row, "", self.chosen[key], self.update_next, bg=bg)
            box.configure(state="normal" if available and self.runner is None else "disabled")
            box.grid(row=0, column=0, sticky="w", padx=(a.px(10), 0), pady=a.px(6))
            name = tk.Frame(row, bg=bg)
            name.grid(row=0, column=1, sticky="w")
            a.label(name, p["name"].upper(), a.f_step, bg=bg).pack(anchor="w")
            if key in mine:
                a.label(name, "THIS COMPUTER", a.f_label, C["accent"], bg=bg).pack(anchor="w")
            state = self.state_of.get(key)
            if state:
                self.status_cell(row, key, state, bg).grid(row=0, column=2, sticky="w")
            else:
                tk.Label(row, text="■ " + p["status"].upper(), font=a.f_label, fg=status_color[p["status"]],
                         bg=bg, anchor="w").grid(row=0, column=2, sticky="w")
            note = p["note"] if available else "Its Unity module isn't installed: add it in Unity Hub."
            a.label(row, note, a.f_small, C["muted"], NOTE_WRAP, bg=bg).grid(row=0, column=3, sticky="w")
            tk.Frame(self.rows, bg=C["line"], height=1).pack(fill="x")
        self.draw_ios_row(modules, saved)
        self.update_next()

    def draw_ios_row(self, modules, saved):
        a = self.app
        row = self.grid_row(C["panel"])
        note = tk.Frame(row, bg=C["panel"])
        note.grid(row=0, column=3, sticky="w")
        if not sc.ios_available():
            a.label(row, "✕", a.f_step, C["gray"], bg=C["panel"]).grid(row=0, column=0, padx=(a.px(14), 0), pady=a.px(8))
            a.label(row, "iOS", a.f_step, C["gray"], bg=C["panel"]).grid(row=0, column=1, sticky="w")
            a.status(row, None, "NOT ON WINDOWS" if HOST == "windows" else "NOT HERE", bg=C["panel"]).grid(
                row=0, column=2, sticky="w")
            a.label(note, "xtool, which builds for iOS, runs on Linux only: build it from a Linux computer.",
                    a.f_small, C["muted"], NOTE_WRAP, bg=C["panel"]).pack(side="left")
            return
        on, module = bool(a.state.get("ios_on")), "ios" in modules
        if "ios" not in self.chosen:
            self.chosen["ios"] = tk.BooleanVar(value=bool(saved) and "ios" in saved)
        if not (on and module):
            self.chosen["ios"].set(False)
        box = a.check(row, "", self.chosen["ios"], self.update_next, bg=C["panel"])
        box.configure(state="normal" if on and module and self.runner is None else "disabled")
        box.grid(row=0, column=0, sticky="w", padx=(a.px(10), 0), pady=a.px(6))
        a.label(row, "iOS", a.f_step, C["text"] if on else C["gray"], bg=C["panel"]).grid(row=0, column=1, sticky="w")
        state = self.state_of.get("ios")
        if state:
            self.status_cell(row, "ios", state, C["panel"]).grid(row=0, column=2, sticky="w")
        else:
            a.status(row, None, "ADVANCED", bg=C["panel"]).grid(row=0, column=2, sticky="w")
        if not on:
            a.label(note, "Builds it and installs it on your iPhone, with xtool.", a.f_small, C["muted"],
                    bg=C["panel"]).pack(side="left")
            a.link(note, "Turn on…", self.turn_ios_on, bg=C["panel"]).pack(side="left", padx=(a.px(6), 0))
        elif not module:
            a.label(note, "Unity's iOS Build Support isn't installed: add it in Unity Hub.", a.f_small, C["muted"],
                    bg=C["panel"]).pack(side="left")
        else:
            bundle = a.state.get("ios_bundle", "")
            a.label(note, ("Bundle id %s" % bundle) if bundle else "Not set up yet", a.f_small, C["muted"],
                    bg=C["panel"]).pack(side="left")
            if self.runner is None:
                a.link(note, "Options…", self.show_ios, bg=C["panel"]).pack(side="left", padx=(a.px(8), 0))

    def status_cell(self, row, key, state, bg):
        """A build's status; when it failed, with a link to its log underneath."""
        a = self.app
        cell = tk.Frame(row, bg=bg)
        a.status(cell, *state, bg=bg).pack(anchor="w")
        log = self.logs.get(key)
        if state[0] is False and log and os.path.isfile(log):
            a.link(cell, "Open log", lambda: open_path(log), bg=bg).pack(anchor="w")
        return cell

    def grid_row(self, bg):  # columns: box, name, status, note (NOTE_WRAP wide at most)
        a = self.app
        row = tk.Frame(self.rows, bg=bg)
        row.pack(fill="x")
        row.columnconfigure(0, minsize=a.px(44))
        row.columnconfigure(1, minsize=a.px(130))
        row.columnconfigure(2, minsize=a.px(150))
        row.columnconfigure(3, weight=1)
        return row

    def targets(self):
        return [k for k, v in self.chosen.items() if v.get()]

    def choose_builds(self):
        path = filedialog.askdirectory(parent=self.app, title="Where the builds go",
                                       initialdir=self.builds.get() or os.path.expanduser("~"))
        if path:
            self.builds.set(os.path.normpath(path))

    def commands(self, new_logs=False):
        """Unity's command for each platform chosen. To build, each one gets a new log (sc.new_log); the
        commands that Show command gives use a plain <platform>.log."""
        a = self.app
        project = os.path.join(a.state.get("out", ""), "ExportedProject")
        builds = self.builds_folder()
        logs = os.path.join(builds, "logs")
        return [(k, sc.build_command(a.state.get("unity", ""), project, k, builds,
                                     sc.new_log(logs, k) if new_logs else os.path.join(logs, k + ".log")))
                for k in self.targets() if k != "ios"]

    # ------------------------------------------------------------ iOS: turning it on, and its options

    def turn_ios_on(self):
        if Dialog.ios_notice(self.app):
            self.app.save(ios_on=True)
            self.chosen.setdefault("ios", tk.BooleanVar()).set(True)
            self.show_ios()

    def turn_ios_off(self):
        self.app.save(ios_on=False)
        if "ios" in self.chosen:
            self.chosen["ios"].set(False)
        self.show_table()

    def show_notice(self):
        if not Dialog.ios_notice(self.app, on=True):
            return

    def show_ios(self):
        self.mode = "ios"
        self.main.pack_forget()
        if self.ios_view is None:
            self.build_ios_view()
        self.ios_view.pack(fill="both", expand=True)
        self.app.show(sc.BUILD)

    def show_table(self):
        self.mode = "table"
        if self.ios_view is not None:
            self.ios_view.pack_forget()
        self.main.pack(fill="both", expand=True)
        self.app.show(sc.BUILD)

    def build_ios_view(self):
        a = self.app
        f = self.ios_view = tk.Frame(self.frame, bg=C["bg"])
        a.heading(f, "iOS build")
        links = tk.Frame(f, bg=C["bg"])
        links.pack(anchor="w", pady=(a.px(4), 0))
        a.label(links, "Advanced: it runs ios/build_ios.sh.  ", fg=C["muted"]).pack(side="left")
        a.link(links, "Show the notice", self.show_notice).pack(side="left")
        a.label(links, "  ·  ", fg=C["muted"]).pack(side="left")
        a.link(links, "Turn iOS off", self.turn_ios_off).pack(side="left")
        a.label(links, "  ·  ", fg=C["muted"]).pack(side="left")
        a.link(links, "xtool's releases", lambda: webbrowser.open(sc.XTOOL_RELEASES)).pack(side="left")

        s = a.state
        self.ios_bundle = tk.StringVar(value=s.get("ios_bundle", ""))
        self.ios_clang = tk.StringVar(value=s.get("ios_clang") or sc.find_clang_dir())
        self.ios_xtool = tk.StringVar(value=s.get("ios_xtool", ""))
        self.ios_install = tk.BooleanVar(value=s.get("ios_install", True))
        fields = tk.Frame(f, bg=C["bg"])
        fields.pack(fill="x", pady=(a.px(12), 0))
        fields.columnconfigure(0, weight=1, uniform="half")
        fields.columnconfigure(1, weight=1, uniform="half")

        def field(column, row, title, variable, hint, choose=None, span=1):
            cell = tk.Frame(fields, bg=C["bg"])
            cell.grid(row=row, column=column, columnspan=span, sticky="new",
                      padx=(0, a.px(16) if column == 0 and span == 1 else 0), pady=(0, a.px(10)))
            a.caps(cell, title, C["text"]).pack(anchor="w", pady=(0, a.px(3)))
            line = tk.Frame(cell, bg=C["bg"])
            line.pack(fill="x")
            a.entry(line, variable).pack(side="left", fill="x", expand=True, ipady=a.px(4))
            if choose:
                a.button(line, "Choose…", choose, small=True).pack(side="left", padx=(a.px(8), 0))
            hint_label = a.label(cell, hint, a.f_small, C["muted"], wrap=680 if span > 1 else 340)
            hint_label.pack(anchor="w", pady=(a.px(2), 0))
            variable.trace_add("write", lambda *x: self.ios_changed())
            return hint_label

        self.bundle_hint = field(0, 0, "Bundle id", self.ios_bundle, self.BUNDLE_HINT)
        field(1, 0, "Clang folder", self.ios_clang, "With clang and llvm-ar, such as a Swift toolchain's usr/bin.",
              self.choose_clang)
        field(0, 1, "xtool %s AppImage" % sc.XTOOL_VERSION, self.ios_xtool, "It builds and signs the .ipa. "
              "Checked against the SHA-256 in docs/BUILDING.md.", self.choose_xtool, span=2)
        self.ios_table = a.panel(f, "Before building", lambda p: a.button(p, "Check again", self.ios_check,
                                                                          small=True, bg=C["panel"]))
        self.ios_table.pack(fill="x")
        self.ios_rows = tk.Frame(self.ios_table, bg=C["panel"])
        self.ios_rows.pack(fill="x")

    def choose_clang(self):
        path = filedialog.askdirectory(parent=self.app, title="The folder with clang and llvm-ar",
                                       initialdir=self.ios_clang.get() or os.path.expanduser("~"))
        if path:
            self.ios_clang.set(os.path.normpath(path))

    def choose_xtool(self):
        path = filedialog.askopenfilename(parent=self.app, title="xtool %s AppImage" % sc.XTOOL_VERSION,
                                          initialdir=os.path.dirname(self.ios_xtool.get()) or os.path.expanduser("~"),
                                          filetypes=[("AppImage", "*.AppImage"), ("All files", "*")])
        if path:
            self.ios_xtool.set(os.path.normpath(path))

    def ios_changed(self):
        if self.ios_pending:
            self.app.after_cancel(self.ios_pending)
        self.ios_pending = self.app.after(600, self.ios_check)

    def current_ios_values(self):
        return (self.ios_bundle.get().strip(), self.ios_clang.get().strip(), self.ios_xtool.get().strip(),
                bool(self.ios_install.get()), self.builds_folder())

    def ios_check(self):
        a = self.app
        self.ios_pending = None
        values = bundle, clang, xtool_beta, install, builds = self.current_ios_values()
        a.save(ios_bundle=bundle, ios_clang=clang, ios_xtool=xtool_beta, ios_install=install)
        self.ios_values = values
        self.ios_results = {}
        self.draw_ios_checks()
        self.update_next()
        modules = getattr(a, "modules", None) or set()
        known = a.state.get("ios_xtool_ok")

        def work():
            fingerprint = None
            try:
                st = os.stat(xtool_beta)
                fingerprint = [xtool_beta, st.st_size, int(st.st_mtime)]
            except OSError:
                pass
            r = {"bundle": sc.check_bundle_id(bundle),
                 "module": sc.Check(True, "Installed with Unity %s" % sc.UNITY_VERSION) if "ios" in modules else
                 sc.Check(False, "Not installed", "Add iOS Build Support to Unity %s in Unity Hub" % sc.UNITY_VERSION),
                 "sdk": sc.check_ios_sdk(),
                 "clang": sc.check_clang(clang)}
            if fingerprint and fingerprint == known and os.access(xtool_beta, os.X_OK):
                r["xtool"] = sc.Check(True, "SHA-256 matches the one in BUILDING.md")
            else:
                r["xtool"] = sc.check_xtool_beta(xtool_beta)
            r["builds"] = (sc.Check(False, "il2cpp can't use a folder with spaces: %s" % builds,
                                    "Choose a builds folder without spaces")
                           if " " in builds else sc.Check(True, os.path.join(builds, "ios")))
            xtool = sc.find_xtool() or (xtool_beta if r["xtool"].ok else "")
            r["account"] = sc.check_xtool_session(xtool)
            r["iphone"] = (sc.check_iphone(xtool) if install else
                           sc.Check(None, "Not needed: you'll install the .ipa yourself"))
            a.later(self.ios_checked, values, r, fingerprint)
        threading.Thread(target=work, daemon=True).start()

    def ios_checked(self, values, results, fingerprint):
        if values != self.ios_values or self.mode != "ios":
            return  # the fields changed meanwhile: a newer check is on its way
        if results["xtool"].ok and fingerprint:
            self.app.save(ios_xtool_ok=fingerprint)
        self.ios_results = results
        self.draw_ios_checks()
        self.update_next()

    def ios_ready(self):
        r = self.ios_results
        need = self.IOS_NEEDS + (("iphone",) if self.ios_install.get() else ())
        return bool(r) and all(k in r and r[k].ok is not False for k in need)

    def draw_ios_checks(self):
        a = self.app
        if not getattr(self, "ios_rows", None):
            return
        for child in self.ios_rows.winfo_children():
            child.destroy()
        r = self.ios_results
        bundle = r.get("bundle")
        if bundle is not None and bundle.ok is False and self.ios_bundle.get().strip():
            self.bundle_hint.configure(text="%s. %s." % (bundle.detail, bundle.fix), fg=C["warn"])
        else:
            self.bundle_hint.configure(text=self.BUNDLE_HINT, fg=C["muted"])
        rows = [("module", "Unity iOS Build Support"), ("sdk", "iOS SDK"), ("clang", "clang for arm64"),
                ("xtool", "xtool AppImage"), ("account", "Apple account"), ("iphone", "iPhone"),
                ("builds", "Goes to")]
        for i, (key, name) in enumerate(rows):
            if i:
                tk.Frame(self.ios_rows, bg=C["line"], height=1).pack(fill="x")
            line = tk.Frame(self.ios_rows, bg=C["panel"])
            line.pack(fill="x", padx=a.px(14), pady=a.px(2))
            line.columnconfigure(0, minsize=a.px(190))
            line.columnconfigure(1, weight=1)
            line.columnconfigure(2, minsize=a.px(130))
            a.label(line, name, a.f_bold, bg=C["panel"]).grid(row=0, column=0, sticky="w")
            check = r.get(key)
            text = "" if check is None else check.detail + (
                "  ·  " + check.fix if check.fix and check.fix != "make-executable" and check.ok is not True else "")
            if key == "builds" and check is not None and check.ok:
                text = middle(text, 56)
            a.label(line, text, a.f_small, C["muted"], wrap=420, bg=C["panel"]).grid(row=0, column=1, sticky="w")
            side = tk.Frame(line, bg=C["panel"])
            side.grid(row=0, column=2, sticky="w")
            if check is None:
                a.status(side, None, "CHECKING", bg=C["panel"]).pack(side="left")
            elif key == "account" and check.ok:
                a.status(side, True, "IN XTOOL", bg=C["panel"]).pack(side="left")
            elif key == "iphone" and check.ok is None and not self.ios_install.get():
                a.status(side, None, "SKIPPED", bg=C["panel"]).pack(side="left")
            else:
                a.status(side, check.ok, bg=C["panel"]).pack(side="left")
            if check is not None and check.fix == "make-executable":
                a.button(side, "Make it runnable", self.make_xtool_runnable, small=True, bg=C["panel"]).pack(
                    side="left", padx=(a.px(6), 0))

    def make_xtool_runnable(self):
        try:
            sc.make_executable(self.ios_xtool.get().strip())
        except OSError as e:
            Dialog.tell(self.app, "Couldn't change it", str(e))
        self.ios_check()

    def ios_command(self):
        a, s = self.app, self.app.state
        out = s.get("out", "")
        xtool_beta = s.get("ios_xtool", "")
        return sc.ios_command(s.get("unity", ""), xtool_beta, sc.find_xtool() or xtool_beta,
                              os.path.join(out, "ExportedProject"), os.path.join(out, "ios-icons"),
                              sc.ios_out(self.builds_folder()), s.get("ios_bundle", ""), s.get("ios_clang", ""),
                              bool(s.get("ios_install", True)))

    # ------------------------------------------------------------ the bar

    def fill_bar(self, left, right):
        a = self.app
        if self.mode == "ios":
            box = a.check(left, "Install on the connected iPhone when the build ends", self.ios_install,
                          self.ios_check, bg=C["rail"])
            box.pack(side="left", pady=(a.px(24), 0))
            self.back = a.button(right, "Back", self.show_table)
            self.back.pack(side="left", padx=(0, a.px(10)))
            self.action = a.button(right, "Build", self.start, "primary")
            self.action.pack(side="left")
            self.next_button = None
            self.update_next()
            return
        top = tk.Frame(left, bg=C["rail"])
        top.pack(fill="x", pady=(a.px(28), 0))
        self.bar_text = a.label(top, "", a.f_small, C["muted"], bg=C["rail"])
        self.bar_text.pack(side="left")
        a.link(top, "Show command", self.show_commands, bg=C["rail"]).pack(side="right")
        self.back = a.button(right, "Back", lambda: a.go(-1))
        self.back.pack(side="left", padx=(0, a.px(10)))
        self.action = a.button(right, "Build", self.start, "primary")
        self.action.pack(side="left", padx=(0, a.px(10)))
        self.next_button = a.button(right, "Next", self.next, "primary")
        self.next_button.pack(side="left")

    def update_next(self):
        a = self.app
        if not getattr(self, "action", None) or not self.action.winfo_exists():
            return
        running = self.runner is not None
        n = len(self.targets())
        self.action.configure(text="CANCEL" if running else "BUILD %d PLATFORM%s" % (n, "" if n == 1 else "S"),
                              command=self.cancel if running else self.start)
        self.action.kind = "ghost" if running else "primary"
        if self.mode == "ios":
            a.enable(self.action, not running and self.ios_ready() and "ios" in self.targets())
            a.enable(self.back, not running)
            return
        a.enable(self.action, running or n > 0)
        if running:
            self.action.configure(bg=C["rail"], fg=C["text"])
        a.enable(self.back, not running)
        a.enable(self.next_button, not running and bool(self.made))

    def show_commands(self):
        commands = [c for _, c in self.commands()]
        if "ios" in self.targets():
            commands.append(self.ios_command())
        text = "\n\n".join(sc.command_text(c) for c in commands) or "Choose a platform first."
        Dialog.tell(self.app, "Build", "The assistant runs these commands, one after the other, with Unity "
                    "closed. You can run them yourself instead.", text, copy=True)

    # ------------------------------------------------------------ building

    def start(self):
        a = self.app
        if self.runner is not None:
            return
        ios = "ios" in self.targets()
        if ios and self.mode != "ios":
            self.show_ios()  # its options and checks come first
            return
        if ios and not self.ios_ready():
            return
        lock = os.path.join(a.state.get("out", ""), "ExportedProject", "Temp", "UnityLockfile")
        if os.path.exists(lock) and not Dialog.ask(a, "Is Unity open?", "The project seems to be open in Unity. "
                                                   "Close Unity first: a build can't use a project the editor has "
                                                   "open.", "Build anyway"):
            return
        if ios:
            out = sc.ios_out(self.builds_folder())
            ours, others = sc.leftovers(out, sc.IOS_OUTPUTS)
            if others:
                Dialog.tell(a, "Choose another builds folder", "%s has files the iOS build didn't make, so the "
                            "assistant won't replace it." % out, "\n".join(others[:12]))
                return
            if os.path.exists(out) and not Dialog.ask(
                    a, "Replace the last iOS build?", "The iOS build needs a new folder each time. The assistant "
                    "deletes the last one from %s first." % out, "Replace it", mono="\n".join(ours) or None):
                return
        a.save(targets=self.targets(), builds=self.builds.get().strip())
        if self.mode == "ios":
            self.show_table()
        self.queue = self.commands(new_logs=True) + ([("ios", None)] if ios else [])
        self.state_of = {k: (None, "WAITING") for k, _ in self.queue}
        self.made, self.logs = {}, {}
        self.runner = True  # busy from here; set to the real Runner below
        self.draw()
        self.next_build()

    def next_build(self):
        a = self.app
        if not self.queue:
            self.runner = None
            self.draw()
            self.bar_text.configure(text="Builds finished: %d of %d made." % (len(self.made), len(self.state_of)))
            a.save(made=self.made)
            self.update_next()
            return
        key, command = self.queue.pop(0)
        if key == "ios":
            self.start_ios()
            return
        self.key, self.log_path, self.tail_at = key, command[-1], 0
        self.logs[key] = self.log_path
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        self.state_of[key] = (None, "BUILDING")
        self.draw()
        a.write_log(self.log, "$ " + sc.command_text(command))
        self.started = time.time()
        try:
            self.runner = Runner(a, command, self.log_path, lambda line: None, self.build_finished, capture=False)
        except OSError as e:
            a.write_log(self.log, "Couldn't start Unity: %s" % e)
            sc.note_in_log(self.log_path, "Couldn't start Unity (%s): %s" % (command[0], e))
            self.state_of[key] = (False, "FAILED")
            self.next_build()
            return
        self.tail(self.runner, key)

    def tail(self, runner, key):
        """Show Unity's log as it writes it (in batch mode Unity writes to its log file only)."""
        if runner is not self.runner or not isinstance(runner, Runner):
            return  # that build is over: the next one has its own
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                f.seek(self.tail_at)
                chunk = f.read()
                self.tail_at = f.tell()
        except OSError:
            chunk = ""
        for line in chunk.splitlines():
            if line.strip():
                self.app.write_log(self.log, line, limit=500)
        elapsed = int(time.time() - self.started)
        if self.bar_text.winfo_exists():
            self.bar_text.configure(text="Building %s · %02d:%02d" % (sc.PLATFORMS[key]["name"], elapsed // 60, elapsed % 60))
        if runner.process.poll() is None:
            self.app.after(700, self.tail, runner, key)

    def build_finished(self, code):
        key = self.key
        output = sc.build_output(self.builds_folder(), key)
        if isinstance(self.runner, Runner) and self.runner.cancelled:
            self.cancelled_rest(key)
        elif code == 0 and os.path.exists(output):
            self.state_of[key] = (True, "DONE")
            self.made[key] = output
        else:
            self.state_of[key] = (False, "FAILED")
            failed = "%s failed (exit code %s)" % (sc.PLATFORMS[key]["name"], code)
            if code == 0:
                failed += ", but %s isn't there" % output
            sc.note_in_log(self.log_path, failed)
            self.app.write_log(self.log, "%s. Unity's log: %s" % (failed, self.log_path))
        self.next_build()

    def cancelled_rest(self, key):
        self.state_of[key] = (None, "CANCELLED")
        for k, _ in self.queue:
            self.state_of[k] = (None, "CANCELLED")
        self.queue = []

    def start_ios(self):
        """Empties the last iOS build's folder (build_ios.sh wants a new one), then runs the script."""
        out = sc.ios_out(self.builds_folder())
        self.key, self.runner = "ios", True  # busy, and no longer the last build's runner
        self.state_of["ios"] = (None, "STARTING")
        self.draw()

        def work():
            try:
                if os.path.exists(out):
                    sc.empty_leftovers(out, sc.IOS_OUTPUTS)
                    os.rmdir(out)
                self.app.later(self.launch_ios, None)
            except OSError as e:
                self.app.later(self.launch_ios, e)
        threading.Thread(target=work, daemon=True).start()

    def launch_ios(self, error):
        a = self.app
        self.log_path = self.logs["ios"] = sc.new_log(os.path.join(self.builds_folder(), "logs"), "ios")
        if error is not None:
            a.write_log(self.log, "Couldn't replace the last iOS build: %s" % error)
            sc.note_in_log(self.log_path, "Couldn't replace the last iOS build: %s" % error)
            self.state_of["ios"] = (False, "FAILED")
            self.next_build()
            return
        command = self.ios_command()
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        a.write_log(self.log, "$ " + sc.command_text(command))
        self.ios_step, self.started, self.ios_problem = -1, time.time(), ""
        try:
            self.runner = Runner(a, command, self.log_path, self.ios_line, self.ios_finished)
        except OSError as e:
            a.write_log(self.log, "Couldn't start ios/build_ios.sh: %s" % e)
            sc.note_in_log(self.log_path, "Couldn't start ios/build_ios.sh: %s" % e)
            self.state_of["ios"] = (False, "FAILED")
            self.next_build()
            return
        self.state_of["ios"] = (None, "PREPARING")
        self.draw()
        self.ios_tick(self.runner)

    def ios_line(self, text):
        self.app.write_log(self.log, text, limit=500)
        self.ios_problem = sc.install_problem(text) or self.ios_problem
        step = sc.ios_step_of(text)
        if step is not None:
            self.ios_step = step
            self.state_of["ios"] = (None, "STEP %d OF %d" % (step + 1, len(sc.IOS_STEPS)))
            self.draw()
            self.ios_bar()

    def ios_tick(self, runner):
        if runner is not self.runner or runner.process.poll() is not None:
            return
        self.ios_bar()
        self.app.after(1000, self.ios_tick, runner)

    def ios_bar(self):
        elapsed = int(time.time() - self.started)
        what = sc.IOS_STEPS[self.ios_step] if self.ios_step >= 0 else "Getting ready"
        if self.bar_text.winfo_exists():
            self.bar_text.configure(text="iOS · %s · %02d:%02d" % (what, elapsed // 60, elapsed % 60))

    def ios_finished(self, code):
        a = self.app
        install = bool(a.state.get("ios_install", True))
        ipa = sc.ios_ipa(sc.ios_out(self.builds_folder()))
        if isinstance(self.runner, Runner) and self.runner.cancelled:
            self.cancelled_rest("ios")
        elif os.path.isfile(ipa) and (code == 0 or install):
            self.made["ios"] = ipa
            installed = code == 0 and install
            a.save(ios_installed=installed, ios_problem="" if installed else self.ios_problem)
            if code == 0:
                self.state_of["ios"] = (True, "INSTALLED" if install else "DONE")
            else:
                self.state_of["ios"] = (False, "NOT INSTALLED")
                sc.note_in_log(self.log_path, "The .ipa was made, but installing it failed (exit code %s)" % code)
                a.write_log(self.log, "The .ipa was made, but installing it failed. " + (
                    self.ios_problem or "Unlock the iPhone, check that it trusts this computer and has Developer "
                    "Mode on, then install it from the last step."))
        else:
            self.state_of["ios"] = (False, "FAILED")
            sc.note_in_log(self.log_path, "iOS failed (exit code %s)" % code)
            a.write_log(self.log, "iOS failed (exit code %s). Logs: %s and %s" % (
                code, self.log_path, sc.ios_out(self.builds_folder())))
        self.next_build()

    def cancel(self):
        if isinstance(self.runner, Runner) and Dialog.ask(self.app, "Cancel the builds?",
                                                          "This stops the build. Builds already made stay.", "Stop"):
            self.runner.cancel()

    def ready(self):
        return self.runner is None and bool(self.made)


# ---------------------------------------------------------------- 6 · Done

def middle(text, size):
    """Shortens a long path in the middle, keeping its start and its file name."""
    if len(text) <= size:
        return text
    keep = size - 1
    return text[:keep // 2] + "…" + text[-(keep - keep // 2):]


class Done(Screen):
    def build(self):
        # Scrolls when it can't fit: several platforms with their notes are taller than the window.
        outer, self.body = self.app.scrolled(self.frame)
        outer.pack(fill="both", expand=True)

    def shown(self):
        a = self.app
        for child in self.body.winfo_children():
            child.destroy()
        f = self.body
        a.label(f, "✓  YOUR BUILDS ARE READY", a.f_hero, C["ok"]).pack(anchor="w")
        made = a.screens[4].made or a.state.get("made", {})
        table = a.panel(f, "What was made")
        table.pack(fill="x", pady=(a.px(14), 0))
        installed = a.state.get("ios_installed")
        items = [("iPhone" if k == "ios" else sc.PLATFORMS[k]["name"],
                  (("Installed · " if installed else "Not installed · ") + path) if k == "ios" else path,
                  "Open folder", (lambda p=path: open_path(p if os.path.isdir(p) else os.path.dirname(p))))
                 for k, path in made.items()]
        project = os.path.join(a.state.get("out", ""), "ExportedProject")
        items.append(("Project", project, "Open in Unity", self.open_unity))
        for name, path, action, command in items:
            row = tk.Frame(table, bg=C["panel"])
            row.pack(fill="x", padx=a.px(14), pady=a.px(5))
            a.button(row, action, command, small=True, bg=C["panel"]).pack(side="right")
            a.label(row, up(name), a.f_step, bg=C["panel"], width=10).pack(side="left")
            a.label(row, middle(path, 58), a.f_mono, C["text"], bg=C["panel"]).pack(side="left", fill="x", expand=True)
        if "ios" in made:
            self.iphone_notes(f, made["ios"], installed)
        if "android" in made:
            self.notes(f, "On Android", [
                "Install it with adb:  adb install -r %s  (it has been tried in the Android emulator only)."
                % made["android"],
                "It's signed with Unity's debug key, as com.example.indestructible. To keep it next to another "
                "app with that id, change ApplicationId in Assets/Editor/BuildAndroid.cs first.",
                "Saves and their backups are in the app's own folder, which only adb can reach."])
        keep = tk.Frame(f, bg=C["keep_bg"], highlightthickness=1, highlightbackground=C["accent"])
        keep.pack(fill="x", pady=(a.px(14), 0))
        a.label(keep, "KEEP THESE ON YOUR OWN DEVICES.", a.f_h2, C["accent"], bg=C["keep_bg"]).pack(
            anchor="w", padx=a.px(14), pady=(a.px(8), 0))
        a.label(keep, "The project and the builds contain the game: don't upload, share or sell them.",
                bg=C["keep_bg"]).pack(anchor="w", padx=a.px(14), pady=(0, a.px(8)))
        tips = tk.Frame(f, bg=C["bg"])
        tips.pack(fill="x", pady=(a.px(14), 0))
        rows = [("Play with others on your network", "Local multiplayer guide", "docs/MULTIPLAYER.md"),
                ("Something doesn't work?", "Troubleshooting", "docs/TROUBLESHOOTING.md"),
                ("How well each platform is tested", "Compatibility", "docs/COMPATIBILITY.md")]
        for column, (text, link, path) in enumerate(rows):
            cell = tk.Frame(tips, bg=C["bg"])
            cell.grid(row=0, column=column, sticky="nw", padx=(0, a.px(28)))
            a.label(cell, text, a.f_small, C["muted"]).pack(anchor="w")
            a.link(cell, link + " →", lambda p=path: doc(p)).pack(anchor="w")
        if HOST == "windows":
            a.label(f, "The first time you host a match, Windows asks whether to let it through the firewall: allow it "
                    "on private networks.", a.f_small, C["muted"], wrap=680).pack(anchor="w", pady=(a.px(12), 0))
        f.top()

    def iphone_notes(self, parent, ipa, installed):
        a = self.app
        a.caps(parent, "On the iPhone").pack(anchor="w", pady=(a.px(12), a.px(2)))
        notes = ["Signed with a free Apple account, the app stops opening after 7 days: build it again to renew it.",
                 "At most 3 apps installed this way at once.",
                 "Saves are in the Files app, with backups in Backup/. Copy it out before deleting the app: deleting "
                 "the app deletes them.",
                 "The first time you host or join a match, iOS asks to use the local network. Allow it."]
        if not installed:
            self.install_box(parent, ipa)
        self.notes(parent, None, notes)

    def notes(self, parent, title, notes):
        a = self.app
        if title:
            a.caps(parent, title).pack(anchor="w", pady=(a.px(12), a.px(2)))
        for text in notes:
            tk.Frame(parent, bg=C["line"], height=1).pack(fill="x")
            line = tk.Frame(parent, bg=C["bg"])
            line.pack(fill="x", pady=a.px(3))
            a.label(line, "i", a.f_bold, C["info"], width=2).pack(side="left", anchor="n")
            a.label(line, text, a.f_small, C["text"], wrap=680).pack(side="left")

    def install_box(self, parent, ipa):
        """Installing again, once the iPhone is ready (no new build needed)."""
        a = self.app
        box = tk.Frame(parent, bg=C["keep_bg"], highlightthickness=1, highlightbackground=C["accent"])
        box.pack(fill="x", pady=(0, a.px(6)))
        text = tk.Frame(box, bg=C["keep_bg"])
        text.pack(side="left", fill="x", expand=True, padx=a.px(14), pady=a.px(8))
        a.label(text, "NOT INSTALLED YET", a.f_h2, C["accent"], bg=C["keep_bg"]).pack(anchor="w")
        self.install_text = a.label(text, a.state.get("ios_problem") or "Connect the iPhone, unlock it, then "
                                    "install.", a.f_small, C["text"], wrap=560, bg=C["keep_bg"])
        self.install_text.pack(anchor="w")
        self.install_log = ""
        self.install_log_link = a.link(text, "Open log", lambda: open_path(self.install_log), bg=C["keep_bg"])
        self.install_button = a.button(box, "Install now", lambda: self.install(ipa), "primary", small=True)
        self.install_button.pack(side="right", padx=a.px(14))

    def install(self, ipa):
        a = self.app
        xtool = sc.find_xtool() or a.state.get("ios_xtool", "")
        command = ["env", "APPIMAGE_EXTRACT_AND_RUN=1"] + sc.install_command(xtool, ipa)
        builds = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(ipa))))
        log = self.install_log = sc.new_log(os.path.join(builds, "logs"), "ios-install")
        self.problem = ""
        self.install_log_link.pack_forget()
        a.enable(self.install_button, False)
        self.install_text.configure(text="Installing… keep the iPhone unlocked.", fg=C["text"])

        def line(text):
            self.problem = sc.install_problem(text) or self.problem
            if text.startswith("[") and self.install_text.winfo_exists():
                self.install_text.configure(text="Installing… " + text.strip("[] ").replace("]", ":"))
        try:
            self.runner = Runner(a, command, log, line, self.installed)
        except OSError as e:
            sc.note_in_log(log, "Couldn't start xtool (%s): %s" % (xtool, e))
            self.install_text.configure(text="Couldn't start xtool: %s" % e, fg=C["warn"])
            self.install_log_link.pack(anchor="w")
            a.enable(self.install_button, True)

    def installed(self, code):
        a = self.app
        self.runner = None
        if code == 0:
            a.save(ios_installed=True, ios_problem="")
            self.shown()
            return
        a.save(ios_problem=self.problem)
        sc.note_in_log(self.install_log, "Installing failed (exit code %s)" % code)
        if self.install_text.winfo_exists():
            self.install_text.configure(text=self.problem or "Installing failed (exit code %s). Unlock the iPhone, "
                                        "check that it trusts this computer, then try again." % code, fg=C["warn"])
            self.install_log_link.pack(anchor="w")
            a.enable(self.install_button, True)

    def open_unity(self):
        a = self.app
        project = os.path.join(a.state.get("out", ""), "ExportedProject")
        try:
            subprocess.Popen([a.state.get("unity", ""), "-projectPath", project], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, **sc.popen_options())
        except OSError as e:
            Dialog.tell(a, "Couldn't open Unity", str(e))

    def fill_bar(self, left, right):
        a = self.app
        a.link(left, "Build more platforms", lambda: a.go(-1), bg=C["rail"]).pack(side="left", pady=(a.px(28), 0))
        self.next_button = a.button(right, "Finish", a.close, "primary")
        self.next_button.pack(side="left")


def main():
    if HOST == "windows":
        try:  # sharp text on high-density screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    App().mainloop()


if __name__ == "__main__":
    main()
