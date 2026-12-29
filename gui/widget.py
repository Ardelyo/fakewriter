"""Small always-on-top status: a full pill, or just a coloured dot."""
import tkinter as tk

from core import win32
from core.engine import ACTIVE, DONE, IDLE, PAUSED

COLORS = {ACTIVE: "#2cc985", PAUSED: "#f2a900", DONE: "#3b8ed0", IDLE: "#777777"}
BG = "#1a1a1a"


class StatusWidget(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.withdraw()
        self.title("FakeWriter status")
        self.protocol("WM_DELETE_WINDOW", lambda: None)   # lives as long as the app
        self.overrideredirect(True)
        self.attributes("-topmost", True, "-alpha", 0.88)
        self.dot = tk.Label(self, text="●", bg=BG, font=("Segoe UI", 11))
        self.dot.pack(side="left", padx=5)
        self.label = tk.Label(self, bg=BG, fg="#cccccc", font=("Consolas", 10), width=34, anchor="w")
        self.geometry("+60+60")
        self.update_idletasks()
        self.hwnd = win32.root_hwnd(self.winfo_id())
        win32.never_take_focus(self.hwnd)
        self._mode = None
        for part in (self, self.dot, self.label):
            part.bind("<ButtonPress-1>", self._grab)
            part.bind("<B1-Motion>", self._drag)

    def _grab(self, e):
        self._offset = e.x_root - self.winfo_x(), e.y_root - self.winfo_y()

    def _drag(self, e):
        self.geometry(f"+{e.x_root - self._offset[0]}+{e.y_root - self._offset[1]}")

    def show(self, mode, status, done, total, upcoming):
        if status == IDLE:
            mode = "Off"
        if mode != self._mode:
            self._mode = mode
            self.label.pack_forget()
            if mode == "Full":
                self.label.pack(side="left", padx=(0, 8), pady=4)
            self.withdraw() if mode == "Off" else self.deiconify()
        if mode == "Off":
            return
        self.dot.configure(fg=COLORS[status])
        if mode == "Full":
            text = upcoming.replace("\n", "↵").replace("\t", "→")
            self.label.configure(text=f"{done}/{total}  {text}")
