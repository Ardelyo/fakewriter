import os
import queue
import random
import time
from tkinter import filedialog

import customtkinter as ctk

from core import config, vscode, win32
from core.engine import ACTIVE, AUTO, DONE, IDLE, KEYS, MOVED, PAUSED, WAITING, Settings
from core.humanizer import CHAR, COMPOSING, COPYING, PERSONAS, Profile, duration, plan
from core.script import LANGUAGES, RUN, WRONG, parse
from gui import tray
from gui.editor import ScriptBox
from gui.widget import COLORS, StatusWidget

COUNTDOWN = 3
CUSTOM = "Custom"
TAKEN = {"F1", "F2", "F3", "F5", "F8", "F9", "F10", "F11", "F12"}     # used all the time in VS Code
SAMPLE = """Hello! This is a sample, so you can try FakeWriter right away.

Press Play below to see how it types. Then click into another window, press F7, and hit any keys."""


def clock(seconds):
    m, s = divmod(round(seconds), 60)
    if m >= 60:
        return f"{m // 60} h {m % 60:02d} min"
    return f"{m} min {s:02d} s" if m else f"{s} s"


class MainWindow(ctk.CTk):
    def __init__(self, engine, cfg, first_run=False):
        ctk.set_appearance_mode("Dark")
        super().__init__()
        self.engine, self.cfg, self.hook, self.icon = engine, cfg, None, None
        self._events = queue.SimpleQueue()
        self._countdown = self._preview = self._apply_job = self._parse_job = None
        self._status = None
        self._shown_status = IDLE
        self._stopped = False                # the stop key was pressed during a countdown
        self._filename, self._opened = "", ""
        self._confirm = (None, 0.0)          # window we warned about, and when
        self.script = parse("")
        self.message = ""

        self.title("FakeWriter")
        self.geometry("1040x720")
        self.minsize(900, 580)
        if os.path.exists("assets/icon.ico"):
            self.iconbitmap("assets/icon.ico")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_left()
        self._build_right()
        self.widget = StatusWidget(self)
        self._load_controls()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._apply()
        if first_run:
            self.editor.set(SAMPLE)
        self._tick()

    # ---- layout ---------------------------------------------------------
    def _build_left(self):
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=16)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=3)
        left.grid_rowconfigure(4, weight=2)

        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(head, text="Text or code", font=("Segoe UI", 14, "bold")).pack(side="left")
        ctk.CTkButton(head, text="Open file", width=80, fg_color="#444", command=self._open).pack(side="right")
        self.editor = ScriptBox(left, self._text_changed)
        self.editor.grid(row=1, column=0, sticky="nsew")
        self.info = ctk.CTkLabel(left, text="", anchor="w", justify="left", text_color="#a0a0a0", wraplength=560)
        self.info.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=3, column=0, sticky="ew", pady=(8, 6))
        ctk.CTkLabel(head, text="Preview", font=("Segoe UI", 14, "bold")).pack(side="left")
        self.preview_btn = ctk.CTkButton(head, text="Play", width=80, fg_color="#444", command=self._toggle_preview)
        self.preview_btn.pack(side="right")
        self.preview = ctk.CTkTextbox(left, font=("Consolas", 13), wrap="word", state="disabled", fg_color="#151515")
        self.preview.grid(row=4, column=0, sticky="nsew")

        self.bar = ctk.CTkProgressBar(left, height=6)
        self.bar.grid(row=5, column=0, sticky="ew", pady=(12, 4))
        self.status = ctk.CTkLabel(left, text="", anchor="w", justify="left", wraplength=560)
        self.status.grid(row=6, column=0, sticky="ew")
        buttons = ctk.CTkFrame(left, fg_color="transparent")
        buttons.grid(row=7, column=0, sticky="ew", pady=(6, 0))
        buttons.grid_columnconfigure((0, 1), weight=1)
        self.start_btn = ctk.CTkButton(buttons, height=38, command=self._start_clicked,
                                       fg_color="#1f9d67", hover_color="#187c51")
        self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(buttons, text="Start over", height=38, fg_color="#555", hover_color="#666",
                      command=self._reset).grid(row=0, column=1, sticky="ew", padx=(6, 0))

    def _build_right(self):
        self.side = ctk.CTkScrollableFrame(self, width=360)
        self.side.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        self.side.grid_columnconfigure(1, weight=1)
        self.row = 0

        self._section("What")
        self.kind = self._choice("This is", ["Auto", "Text", "Code"], self._kind_changed)
        self.vscode_btn = ctk.CTkButton(self.side, text="Set up VS Code for typing code", fg_color="#444",
                                        command=self._open_vscode)
        self.vscode_btn.grid(row=self.row, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.row += 1

        self._section("Who is typing")
        self.persona = self._choice("Typist", list(PERSONAS), self._persona_picked)
        self.mood = self._choice("Text is being", ["Copied", "Composed"])
        self.drive = self._choice("Driven by", ["Your keys", "Itself"])

        self._section("Keys")
        self.hotkey = self._menu("Main key", list(win32.HOTKEYS))
        self.backspace = self._choice("Your Backspace", ["Natural", "Strict"])
        self.newline = self._choice("Line break", ["Enter", "Shift+Enter"])
        self.line_sync = self._switch("Only Enter makes a line break")
        self.loop = self._switch("Start over at the end")

        self._section("Where")
        self.lock_window = self._switch("Stay in the window where I start")
        self.guard = self._switch("Pause if I click or move the cursor")
        self.app_mode = self._choice("Apps", ["All", "Only", "Except"])
        self.apps = ctk.CTkEntry(self.side, placeholder_text="notepad.exe, code.exe")
        self.apps.grid(row=self.row, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.apps.bind("<KeyRelease>", lambda e: self._changed())
        self.row += 1

        self._section("Invisibility")
        self.widget_mode = self._choice("Status widget", ["Full", "Dot", "Off"])
        self.hide_window = self._switch("Hide this window while typing")
        self.hide_capture = self._switch("Leave out of recordings and shares")

        self._section("Fine tuning")
        self.wpm = self._slider("Speed", 15, 160, 145, lambda v: f"{v:.0f} WPM", self._customised)
        self.errors = self._slider("Typos", 0, 0.15, 150, lambda v: "none" if v < 5e-4 else f"{v:.1%}", self._customised)
        self.rethink = self._slider("Restarted words", 0, 0.1, 100, lambda v: "none" if v < 5e-4 else f"{v:.1%}", self._customised)
        self.pauses = self._slider("Thinking pauses", 0, 2.5, 25, lambda v: f"{v:.1f}x")
        self.completion = self._slider("Code completion", 0, 1, 20, lambda v: "none" if v < 0.01 else f"{v:.0%}")
        self.leftover = self._slider("Typos left in text", 0, 0.1, 20, lambda v: "none" if v < 0.001 else f"{v:.1%}")

    def _section(self, title):
        ctk.CTkLabel(self.side, text=title, font=("Segoe UI", 14, "bold")).grid(
            row=self.row, column=0, columnspan=2, sticky="w", padx=8, pady=(14 if self.row else 2, 2))
        self.row += 1

    def _place(self, label, control):
        ctk.CTkLabel(self.side, text=label).grid(row=self.row, column=0, sticky="w", padx=8, pady=4)
        control.grid(row=self.row, column=1, sticky="e", padx=8, pady=4)
        self.row += 1
        return control

    def _choice(self, label, values, command=None):
        return self._place(label, ctk.CTkSegmentedButton(self.side, values=values, command=command or self._changed))

    def _menu(self, label, values):
        return self._place(label, ctk.CTkOptionMenu(self.side, values=values, width=120, command=self._changed))

    def _switch(self, label):
        s = ctk.CTkSwitch(self.side, text=label, command=self._changed)
        s.grid(row=self.row, column=0, columnspan=2, sticky="w", padx=8, pady=4)
        self.row += 1
        return s

    def _slider(self, label, lo, hi, steps, fmt, command=None):
        box = ctk.CTkFrame(self.side, fg_color="transparent")
        value = ctk.CTkLabel(box, width=62, anchor="e")
        slider = ctk.CTkSlider(box, from_=lo, to=hi, number_of_steps=steps, width=125)
        slider.pack(side="left")
        value.pack(side="left")

        def put(v):
            slider.set(v)
            value.configure(text=fmt(v))

        def moved(v):
            value.configure(text=fmt(v))
            (command or self._changed)()

        slider.configure(command=moved)
        slider.put = put
        self._place(label, box)
        return slider

    # ---- settings <-> controls ------------------------------------------
    def _load_controls(self):
        c, s, p = self.cfg, self.cfg.settings, self.cfg.settings.profile
        self.kind.set(c.kind if c.kind in ("Auto", "Text", "Code") else "Auto")
        self.drive.set("Itself" if s.drive == AUTO else "Your keys")
        self.persona.set(c.persona if c.persona in PERSONAS else "")
        self.mood.set("Composed" if p.mood == COMPOSING else "Copied")
        self.wpm.put(p.wpm)
        self.pauses.put(p.pauses)
        self.errors.put(p.error_rate)
        self.rethink.put(p.rethink)
        self.completion.put(p.completion)
        self.leftover.put(p.leftover)
        self.backspace.set(s.backspace)
        self.newline.set("Shift+Enter" if s.soft_newline else "Enter")
        self.hotkey.set(c.hotkey if c.hotkey in win32.HOTKEYS else "F7")
        self.app_mode.set(s.app_mode)
        if s.apps:
            self.apps.insert(0, ", ".join(map(str, s.apps)))
        self.widget_mode.set(c.widget)
        for switch, on in ((self.line_sync, s.line_sync), (self.loop, s.loop), (self.lock_window, s.lock_window),
                           (self.guard, s.guard), (self.hide_window, c.hide_window),
                           (self.hide_capture, c.hide_capture)):
            switch.select() if on else switch.deselect()

    def _persona_picked(self, name):
        self.wpm.put(PERSONAS[name]["wpm"])
        self.errors.put(PERSONAS[name]["error_rate"])
        self.rethink.put(PERSONAS[name]["rethink"])
        self._changed()

    def _customised(self, *_):
        self.persona.set("")
        self._changed()

    def _kind_changed(self, *_):
        self._changed()
        self._text_changed()

    def _changed(self, *_):
        if self._apply_job:
            self.after_cancel(self._apply_job)
        self._apply_job = self.after(150, self._apply)

    def _profile(self):
        return Profile(wpm=round(self.wpm.get()), error_rate=round(self.errors.get(), 4),
                       rethink=round(self.rethink.get(), 4), pauses=round(self.pauses.get(), 2),
                       leftover=round(self.leftover.get(), 4), completion=round(self.completion.get(), 2),
                       mood=COMPOSING if self.mood.get() == "Composed" else COPYING,
                       layout=win32.keyboard_layout())

    def _apply(self):
        self._apply_job = None
        c = self.cfg
        c.settings = Settings(
            profile=self._profile(), drive=AUTO if self.drive.get() == "Itself" else KEYS,
            backspace=self.backspace.get(), line_sync=bool(self.line_sync.get()),
            soft_newline=self.newline.get() == "Shift+Enter", loop=bool(self.loop.get()),
            lock_window=bool(self.lock_window.get()), guard=bool(self.guard.get()), app_mode=self.app_mode.get(),
            apps=[a.strip() for a in self.apps.get().split(",") if a.strip()])
        c.persona, c.kind = self.persona.get() or CUSTOM, self.kind.get()
        c.hotkey, c.widget = self.hotkey.get(), self.widget_mode.get()
        c.hide_window, c.hide_capture = bool(self.hide_window.get()), bool(self.hide_capture.get())
        self.engine.update_settings(c.settings)
        if self.hook:
            self.hook.hotkey = c.hotkey
        self.update_idletasks()
        for hwnd in (win32.root_hwnd(self.winfo_id()), self.widget.hwnd):
            win32.hide_from_capture(hwnd, c.hide_capture)
        try:
            config.save(c)
        except OSError as e:
            self.message = f"Settings were not saved: {e}"
        self._describe()
        self._status = None

    # ---- the script -----------------------------------------------------
    def _text_changed(self):
        if self._parse_job:
            self.after_cancel(self._parse_job)
        self._parse_job = self.after(150, self._parse)

    def _parse(self):
        self._parse_job = None
        text = self.editor.get()
        if self._filename and text != self._opened:      # something else was pasted over the opened file
            before = set(self._opened.split("\n"))
            lines = text.split("\n")
            if sum(x in before for x in lines) < len(lines) / 2:
                self._filename = ""
        self.message = ""
        self.script = parse(text, self.kind.get(), self._filename, self.editor.stop_lines())
        self.engine.set_script(self.script)
        self._describe()

    def _describe(self):
        """One line: what this is, how long it takes, and what could go wrong."""
        s = self.script
        if not s.text:
            self.info.configure(text="Paste something. Click a line number to make FakeWriter wait there.")
            return
        sample = s.text[:3000]
        runs = [duration(plan(sample, 0, self.cfg.settings.profile, random.Random(n), code=s.code)) for n in range(3)]
        seconds = sum(runs) / 3 * len(s.text) / len(sample)
        seconds += sum(x.seconds for x in s.stops)
        lines = s.text.count("\n") + 1
        parts = [LANGUAGES[s.language][0] + " code" if s.language else "Code" if s.code else "Text",
                 f"{lines} line{'s' * (lines > 1)}", f"about {clock(seconds)}"]
        stops = sum(x.seconds == 0 for x in s.stops)
        if stops:
            parts.append(f"{stops} stop{'s' * (stops > 1)}")
        text = ", ".join(parts) + "."
        if s.code and self.cfg.hotkey in TAKEN:
            text += f" {self.cfg.hotkey} already does something in VS Code; F7 is safer."
        self.info.configure(text=" ".join([text, *s.warnings]))

    def _open(self):
        path = filedialog.askopenfilename(filetypes=[("All files", "*.*"), ("Text", "*.txt *.md")])
        if path:
            try:
                with open(path, encoding="utf-8-sig") as fh:
                    content = fh.read()
            except (OSError, UnicodeDecodeError) as e:
                self.message = f"Could not open the file: {e}"
                return
            self._filename, self._opened = os.path.basename(path), content.replace("\r\n", "\n")
            self.editor.set(content)

    def _open_vscode(self):
        try:
            vscode.launch(self.script.language)
            self.message = "Opening a separate VS Code. Your own VS Code is not changed. " \
                           f"Click into its editor, then press {self.cfg.hotkey}."
        except OSError as e:
            self.message = str(e)

    def _toggle_preview(self):
        if self._preview:
            self.after_cancel(self._preview)
            self._preview = None
            self.preview_btn.configure(text="Play")
            return
        text, code = self.script.text[:1500], self.script.code
        if not text:
            return
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.configure(state="disabled")
        self.preview_btn.configure(text="Stop")
        self._preview_step(iter(plan(text, 0, self._profile(), code=code)), None)

    def _preview_step(self, actions, action):
        following = None
        self.preview.configure(state="normal")
        while action:
            if action.kind == CHAR:
                self.preview.insert("end-1c", action.char)
            else:
                self.preview.delete("end-2c", "end-1c")
            following = next(actions, None)
            if not (following and following.glue):
                break
            action = following
        else:
            following = next(actions, None)
        self.preview.configure(state="disabled")
        self.preview.see("end")
        if following is None:
            self._preview = None
            self.preview_btn.configure(text="Play")
            return
        self._preview = self.after(max(1, int(following.gap * 1000)), self._preview_step, actions, following)

    # ---- controls -------------------------------------------------------
    def hotkey_pressed(self, name):
        """Runs on the hook thread: only take note, the window thread does the work."""
        hwnd, _, ours = win32.foreground()
        self._events.put((name, None if ours else hwnd))

    def _not_ready(self, hwnd):
        """Reason not to begin in this window, or ''. A warning can be overruled by asking again."""
        if not self.script.text:
            return "There is nothing to type yet. Paste a text first."
        if not hwnd:
            return f"Click into the window where the text should go, then press {self.cfg.hotkey}."
        if win32.out_of_reach(hwnd):
            return "That window runs as administrator, so Windows blocks FakeWriter there. " \
                   "Start it normally, or run FakeWriter as administrator too."
        exe = win32.foreground()[1]
        if not self.engine.allowed(exe):
            return f"{exe} is not one of the apps you allowed under 'Where'."
        why = vscode.problem(exe, win32.window_title(hwnd)) if self.script.code else ""
        if why and not (self._confirm[0] == hwnd and time.monotonic() - self._confirm[1] < 15):
            self._confirm = (hwnd, time.monotonic())
            return why + f" Press {self.cfg.hotkey} again to type here anyway."
        return ""

    def _main_key(self, hwnd):
        if self.engine.status == ACTIVE:
            self.engine.pause()
            return
        if self._parse_job:                  # text pasted a moment ago
            self.after_cancel(self._parse_job)
            self._parse()
        if self.engine.status in (IDLE, DONE):
            self.message = self._not_ready(hwnd)
            if self.message:
                self._status = None
                if self.state() == "withdrawn":
                    self._show(True)
                return
        elif not hwnd:
            self.message = f"Go back to the window where you were typing, then press {self.cfg.hotkey}."
            return
        elif not self.engine.allowed(win32.foreground()[1]):
            self.message = f"{win32.foreground()[1]} is not one of the apps you allowed under 'Where'."
            return
        self.message = ""
        self.engine.start(hwnd)

    def _cancel_countdown(self):
        if self._countdown:
            self.after_cancel(self._countdown)
            self._countdown = self._status = None

    def _start_clicked(self):
        if self._countdown:
            self._cancel_countdown()
        elif self.engine.status == ACTIVE:
            self.engine.pause()
        else:
            self._stopped = False
            self._count(COUNTDOWN)

    def _count(self, n):
        if n:
            self.start_btn.configure(text=f"Click the target window... {n}")
            self._countdown = self.after(1000, self._count, n - 1)
            return
        self._countdown = self._status = None
        self._handle_events()                # a stop pressed just now wins
        if self._stopped or self.engine.status == ACTIVE:
            return
        hwnd, _, ours = win32.foreground()
        self._main_key(None if ours else hwnd)

    def _reset(self):
        self._cancel_countdown()
        self.engine.reset()
        self.message = ""
        self._status = None

    def _show(self, on):
        if on:
            self.deiconify()
            self.lift()
        else:
            self.withdraw()

    def _handle_events(self):
        """False when the app is closing."""
        while not self._events.empty():
            name, hwnd = self._events.get()
            if name == "show":
                self._show(self.state() == "withdrawn")
            elif name == "quit":
                self._close()
                return False
            else:
                self._cancel_countdown()
                self._stopped = name == "stop"
                if name == "main":
                    self._main_key(hwnd)
                elif name == "finish":
                    self.message = ""
                    self.engine.finish_block(hwnd)
        return True

    def _tick(self):
        self.engine.check_click()
        if not self._handle_events():
            return
        self._refresh()
        self.after(30, self._tick)

    def _where(self):
        """What the current stop is asking for."""
        stop, key = self.engine.stop, self.cfg.hotkey
        if not stop:
            return ""
        if stop.kind == RUN:
            return f"Your turn: save and run it. Then click back to the end of the code and press {key}."
        if stop.kind == WRONG:
            return f"The mistake is on screen. Press {key} to fix it."
        return f"Waiting{': ' + stop.name if stop.name else ''}. Press {key} to continue."

    def _refresh(self):
        e, key = self.engine, self.cfg.hotkey
        done, total = e.progress()
        state = (e.status, done, total, e.notice, self.message)
        if state == self._status:
            return
        self._status = state
        if not self._countdown:
            self.start_btn.configure(text={ACTIVE: "Pause", PAUSED: "Resume in 3 s", WAITING: "Continue in 3 s",
                                           DONE: "Again in 3 s"}.get(e.status, "Start in 3 s"))
        self.bar.set(done / total if total else 0)
        self.bar.configure(progress_color=COLORS[e.status])
        waiting = self._where() if e.status == WAITING else ""
        self.status.configure(text=e.notice or self.message or waiting or (
            f"{e.status}, {done} of {total} characters.\n"
            f"{key}: start, pause, continue     Shift+{key}: finish this block     Ctrl+{key}: stop at once"))
        trouble = e.notice or self.message
        if trouble and self.state() == "withdrawn" and not self._stopped:
            # the window that explains it is hidden, so the widget says it, briefly
            self.widget.show("Full", e.status, f"Paused. Click back to the end, then {key}" if e.notice == MOVED else trouble)
        else:
            self.widget.show(self.cfg.widget, e.status, waiting or f"{done}/{total}  {e.upcoming()}")
        if e.status != self._shown_status:
            self._shown_status = e.status
            if self.cfg.hide_window and e.status == ACTIVE:
                self._show(False)

    def start_tray(self):
        self.icon = tray.start(lambda: self._events.put(("show", None)), lambda: self._events.put(("quit", None)))

    def _close(self):
        self._apply()
        if self.icon:
            self.icon.stop()
        self.destroy()
