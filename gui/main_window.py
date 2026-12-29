import os
import queue
from tkinter import filedialog

import customtkinter as ctk

from core import config, win32
from core.engine import ACTIVE, AUTO, DONE, IDLE, KEYS, PAUSED, Settings
from core.humanizer import CHAR, PRESETS, Profile, plan
from gui.widget import COLORS, StatusWidget

COUNTDOWN = 3


class MainWindow(ctk.CTk):
    def __init__(self, engine, cfg):
        ctk.set_appearance_mode("Dark")
        super().__init__()
        self.engine, self.cfg, self.hook = engine, cfg, None
        self._hotkeys = queue.SimpleQueue()
        self._countdown = self._preview = self._apply_job = None
        self._status = None
        self._hidden_by_us = False

        self.title("FakeWriter")
        self.geometry("980x680")
        self.minsize(860, 560)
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
        self._tick()

    # ---- layout ---------------------------------------------------------
    def _build_left(self):
        left = ctk.CTkFrame(self, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=16)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=3)
        left.grid_rowconfigure(3, weight=2)

        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(head, text="Text to type", font=("Segoe UI", 14, "bold")).pack(side="left")
        ctk.CTkButton(head, text="Open file", width=80, fg_color="#444", command=self._open).pack(side="right")
        self.text = ctk.CTkTextbox(left, font=("Consolas", 13), wrap="word", undo=True)
        self.text.grid(row=1, column=0, sticky="nsew")
        self.text.bind("<<Modified>>", self._text_changed)

        head = ctk.CTkFrame(left, fg_color="transparent")
        head.grid(row=2, column=0, sticky="ew", pady=(12, 6))
        ctk.CTkLabel(head, text="Preview", font=("Segoe UI", 14, "bold")).pack(side="left")
        self.preview_btn = ctk.CTkButton(head, text="Play", width=80, fg_color="#444", command=self._toggle_preview)
        self.preview_btn.pack(side="right")
        self.preview = ctk.CTkTextbox(left, font=("Consolas", 13), wrap="word", state="disabled", fg_color="#151515")
        self.preview.grid(row=3, column=0, sticky="nsew")

        self.bar = ctk.CTkProgressBar(left, height=6)
        self.bar.grid(row=4, column=0, sticky="ew", pady=(12, 4))
        self.status = ctk.CTkLabel(left, text="", anchor="w", justify="left", wraplength=520)
        self.status.grid(row=5, column=0, sticky="ew")
        buttons = ctk.CTkFrame(left, fg_color="transparent")
        buttons.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        buttons.grid_columnconfigure((0, 1), weight=1)
        self.start_btn = ctk.CTkButton(buttons, height=38, command=self._start_clicked, fg_color="#1f9d67", hover_color="#187c51")
        self.start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(buttons, text="Stop and rewind", height=38, fg_color="#8f2f2f", hover_color="#742626",
                      command=self._stop).grid(row=0, column=1, sticky="ew", padx=(6, 0))

    def _build_right(self):
        self.side = ctk.CTkScrollableFrame(self, width=350)
        self.side.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        self.side.grid_columnconfigure(1, weight=1)
        self.row = 0

        self._section("Rhythm")
        self.drive = self._choice("Typing", ["Your keys", "Automatic"])
        self.wpm = self._slider("Speed", 15, 160, 145, lambda v: f"{v:.0f} WPM")
        self.pauses = self._slider("Thinking pauses", 0, 2.5, 25, lambda v: f"{v:.1f}x")

        self._section("Imperfection")
        self.preset = self._choice("Style", list(PRESETS), self._preset_picked)
        self.errors = self._slider("Typos", 0, 0.15, 30, lambda v: f"{v:.1%}", self._customised)
        self.rethink = self._slider("Restarted words", 0, 0.1, 25, lambda v: f"{v:.1%}", self._customised)
        self.leftover = self._slider("Typos left in", 0, 0.1, 20, lambda v: "none" if v < 0.001 else f"{v:.1%}")

        self._section("Keys")
        self.backspace = self._choice("Your Backspace", ["Natural", "Strict"])
        self.newline = self._choice("Line break", ["Enter", "Shift+Enter"])
        self.line_sync = self._switch("Only Enter makes a line break")
        self.loop = self._switch("Start over at the end")
        self.hotkey = self._menu("Hotkey", list(win32.HOTKEYS))

        self._section("Where")
        self.lock_window = self._switch("Stay in the window where I start")
        self.app_mode = self._choice("Apps", ["All", "Only", "Except"])
        self.apps = ctk.CTkEntry(self.side, placeholder_text="notepad.exe, code.exe")
        self.apps.grid(row=self.row, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        self.apps.bind("<KeyRelease>", lambda e: self._changed())
        self.row += 1

        self._section("Invisibility")
        self.widget_mode = self._choice("Status widget", ["Full", "Dot", "Off"])
        self.hide_window = self._switch("Hide this window while typing")
        self.hide_capture = self._switch("Leave out of recordings and shares")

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
        self.drive.set("Automatic" if s.drive == AUTO else "Your keys")
        self.wpm.put(p.wpm)
        self.pauses.put(p.pauses)
        if c.preset in PRESETS:
            self.preset.set(c.preset)
        self.errors.put(p.error_rate)
        self.rethink.put(p.rethink)
        self.leftover.put(p.leftover)
        self.backspace.set(s.backspace)
        self.newline.set("Shift+Enter" if s.soft_newline else "Enter")
        self.hotkey.set(c.hotkey if c.hotkey in win32.HOTKEYS else "F12")
        self.app_mode.set(s.app_mode)
        if s.apps:
            self.apps.insert(0, ", ".join(map(str, s.apps)))
        self.widget_mode.set(c.widget)
        for switch, on in ((self.line_sync, s.line_sync), (self.loop, s.loop), (self.lock_window, s.lock_window),
                           (self.hide_window, c.hide_window), (self.hide_capture, c.hide_capture)):
            switch.select() if on else switch.deselect()

    def _preset_picked(self, name):
        self.errors.put(PRESETS[name]["error_rate"])
        self.rethink.put(PRESETS[name]["rethink"])
        self.pauses.put(PRESETS[name]["pauses"])
        self.leftover.put(PRESETS[name]["leftover"])
        self._changed()

    def _customised(self, *_):
        self.preset.set("")
        self._changed()

    def _changed(self, *_):
        if self._apply_job:
            self.after_cancel(self._apply_job)
        self._apply_job = self.after(150, self._apply)

    def _profile(self):
        return Profile(wpm=round(self.wpm.get()), error_rate=round(self.errors.get(), 4),
                       rethink=round(self.rethink.get(), 4), pauses=round(self.pauses.get(), 2),
                       leftover=round(self.leftover.get(), 4))

    def _apply(self):
        self._apply_job = None
        c = self.cfg
        c.settings = Settings(
            profile=self._profile(), drive=AUTO if self.drive.get() == "Automatic" else KEYS,
            backspace=self.backspace.get(), line_sync=bool(self.line_sync.get()),
            soft_newline=self.newline.get() == "Shift+Enter", loop=bool(self.loop.get()),
            lock_window=bool(self.lock_window.get()), app_mode=self.app_mode.get(),
            apps=[a.strip() for a in self.apps.get().split(",") if a.strip()])
        c.preset, c.hotkey, c.widget = self.preset.get(), self.hotkey.get(), self.widget_mode.get()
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
            self.engine.error = f"Settings were not saved: {e}"
        self._status = None

    # ---- text and preview -----------------------------------------------
    def _text_changed(self, _=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.engine.set_text(self.text.get("1.0", "end-1c"))

    def _open(self):
        path = filedialog.askopenfilename(filetypes=[("Text", "*.txt *.md"), ("All files", "*.*")])
        if path:
            try:
                with open(path, encoding="utf-8-sig") as fh:
                    content = fh.read()
            except (OSError, UnicodeDecodeError) as e:
                self.engine.error = f"Could not open the file: {e}"
                return
            self.text.delete("1.0", "end")
            self.text.insert("1.0", content)

    def _toggle_preview(self):
        if self._preview:
            self.after_cancel(self._preview)
            self._preview = None
            self.preview_btn.configure(text="Play")
            return
        text = self.text.get("1.0", "end-1c")[:1500] or \
            "This is how the current settings look. Small slips happen, and most of them get fixed right away."
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.configure(state="disabled")
        self.preview_btn.configure(text="Stop")
        self._preview_step(iter(plan(text, 0, self._profile())), None)

    def _preview_step(self, actions, action):
        if action:
            self.preview.configure(state="normal")
            if action.kind == CHAR:
                self.preview.insert("end-1c", action.char)
            else:
                self.preview.delete("end-2c", "end-1c")
            self.preview.configure(state="disabled")
            self.preview.see("end")
        following = next(actions, None)
        if following is None:
            self._preview = None
            self.preview_btn.configure(text="Play")
            return
        self._preview = self.after(max(1, int(following.gap * 1000)), self._preview_step, actions, following)

    # ---- controls -------------------------------------------------------
    def hotkey_pressed(self, modifier):
        """Runs on the hook thread: only take note, the window thread does the work."""
        hwnd, _, ours = win32.foreground()
        self._hotkeys.put((modifier, None if ours else hwnd))

    def _start_clicked(self):
        if self._countdown:
            self.after_cancel(self._countdown)
            self._countdown = self._status = None
        elif self.engine.status == ACTIVE:
            self.engine.pause()
        elif self.engine.source:
            self._count(COUNTDOWN)

    def _count(self, n):
        if n:
            self.start_btn.configure(text=f"Click the target window... {n}")
            self._countdown = self.after(1000, self._count, n - 1)
            return
        self._countdown = self._status = None
        hwnd, _, ours = win32.foreground()
        self.engine.start(None if ours else hwnd)

    def _stop(self):
        if self._countdown:
            self.after_cancel(self._countdown)
            self._countdown = None
        self.engine.reset()
        self._status = None

    def _show(self, on):
        self._hidden_by_us = not on
        if on:
            self.deiconify()
            self.lift()
        else:
            self.withdraw()

    def _tick(self):
        while not self._hotkeys.empty():
            modifier, hwnd = self._hotkeys.get()
            if modifier == "ctrl":
                self._stop()
            elif modifier == "shift":
                self._show(self.state() == "withdrawn")
            else:
                self.engine.toggle(hwnd)
        self._refresh()
        self.after(30, self._tick)

    def _refresh(self):
        e = self.engine
        done, total = e.progress()
        state = (e.status, done, total, e.error)
        if state == self._status:
            return
        was = self._status[0] if self._status else None
        self._status = state
        key = self.cfg.hotkey
        if not self._countdown:
            self.start_btn.configure(text={ACTIVE: "Pause", PAUSED: "Resume in 3 s", DONE: "Again in 3 s"}.get(
                e.status, "Start in 3 s"))
        self.bar.set(done / total if total else 0)
        self.bar.configure(progress_color=COLORS[e.status])
        self.status.configure(text=e.error or (
            f"{e.status}, {done} of {total} characters.  {key}: start/pause   Ctrl+{key}: stop   Shift+{key}: show/hide"))
        self.widget.show(self.cfg.widget, e.status, done, total, e.upcoming())
        if self.cfg.hide_window and was != e.status:
            if e.status == ACTIVE:
                self._show(False)
            elif self._hidden_by_us and e.error:
                self._show(True)

    def _close(self):
        self._apply()
        self.destroy()
