"""Text box with line numbers. Clicking a number adds or removes a stop before that line."""
import tkinter as tk

import customtkinter as ctk

BG, FG, STOP = "#1d1e1e", "#6d6d6d", "#b58cff"


class ScriptBox(ctk.CTkFrame):
    def __init__(self, parent, on_change):
        super().__init__(parent)
        self.on_change = on_change
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.gutter = tk.Canvas(self, width=52, bg=BG, highlightthickness=0, cursor="hand2")
        self.gutter.grid(row=0, column=0, sticky="ns", padx=(4, 0), pady=4)
        self.box = ctk.CTkTextbox(self, font=("Consolas", 13), wrap="none", undo=True, corner_radius=0, fg_color=BG)
        self.box.grid(row=0, column=1, sticky="nsew", padx=(0, 4), pady=4)
        self.box.tag_config("stop", background="#2c2540")
        self.box.bind("<<Modified>>", self._modified)
        self.gutter.bind("<Button-1>", self._clicked)
        self._drawn = None
        self._watch()

    def _modified(self, _):
        if self.box.edit_modified():
            self.box.edit_modified(False)
            self.on_change()

    def get(self):
        return self.box.get("1.0", "end-1c")

    def set(self, text):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", text)

    def stop_lines(self):
        """0-based numbers of the lines to stop before."""
        ranges = [str(x) for x in self.box.tag_ranges("stop")]
        lines = set()
        for a, b in zip(ranges[::2], ranges[1::2]):
            first, (last, column) = int(a.split(".")[0]), map(int, b.split("."))
            lines.update(range(first - 1, last if column else last - 1))
        return frozenset(lines)

    def _clicked(self, e):
        line = int(self.box.index(f"@0,{e.y}").split(".")[0])
        have = line - 1 in self.stop_lines()
        self.box.tag_remove("stop", f"{line}.0", f"{line + 1}.0")
        if not have:
            self.box.tag_add("stop", f"{line}.0", f"{line + 1}.0")
        self.on_change()

    def _watch(self):
        """Redraw the numbers when the visible part changes."""
        visible, stops = [], self.stop_lines()
        i = self.box.index("@0,0")
        while True:
            info = self.box.dlineinfo(i)
            if not info:
                break
            line = int(i.split(".")[0])
            visible.append((line, info[1] + info[3] // 2, line - 1 in stops))
            following = self.box.index(f"{line + 1}.0")
            if int(following.split(".")[0]) == line:
                break
            i = following
        if visible != self._drawn:
            self._drawn = visible
            self.gutter.delete("all")
            scale = self.gutter.winfo_width() / 52 if self.gutter.winfo_width() > 1 else 1
            for line, y, stop in visible:
                if stop:
                    self.gutter.create_oval(5 * scale, y - 5 * scale, 15 * scale, y + 5 * scale, fill=STOP, outline="")
                self.gutter.create_text(46 * scale, y, text=str(line), anchor="e", fill=STOP if stop else FG,
                                        font=("Consolas", 10))
        self.after(80, self._watch)
