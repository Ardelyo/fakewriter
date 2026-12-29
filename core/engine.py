"""Typing session: what is on screen, what comes next, and when it is sent."""
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from .humanizer import BACK, CHAR, Profile, plan, with_leftovers

IDLE, ACTIVE, PAUSED, DONE = "Idle", "Active", "Paused", "Done"
KEYS, AUTO = "Keys", "Auto"
SWALLOW_AFTER_END = 1.2   # seconds without a key press before the keyboard is yours again
CHUNK = 200               # characters planned ahead, so long texts stay instant
MAX_QUEUE = 3             # presses remembered when you are faster than the WPM limit


@dataclass
class Settings:
    profile: Profile = field(default_factory=Profile)
    drive: str = KEYS            # Keys: one press, one action. Auto: types by itself
    backspace: str = "Natural"   # Natural | Strict
    line_sync: bool = False      # only Enter produces a line break
    soft_newline: bool = False   # Shift+Enter, for chat apps where Enter sends
    loop: bool = False
    lock_window: bool = True     # stay in the window where typing started
    app_mode: str = "All"        # All | Only | Except
    apps: list = field(default_factory=list)


class Engine:
    """`sender` types; `window()` returns (window id, exe name, is_ours)."""

    def __init__(self, sender, window, settings=None, rng=None, clock=time.monotonic):
        self.sender, self.window = sender, window
        self.settings = settings or Settings()
        self.rng, self.clock = rng or random.Random(), clock
        # _io serialises everything that changes the document and is held while sending.
        # The hook thread must only ever take _cv: Windows runs the hook *inside*
        # SendInput, so a hook waiting for the sender would freeze the keyboard.
        self._io = threading.RLock()
        self._cv = threading.Condition(threading.RLock())
        self.source = self.target = ""
        self.status, self.locked, self.error = IDLE, None, ""
        self._last_emit = self._quiet_until = 0.0
        self._running = False
        self._restart()

    # ---- document state -------------------------------------------------
    def _restart(self):
        self.target = with_leftovers(self.source, self.settings.profile.leftover, self.rng)
        self.typed, self.pos = [], 0
        self._queue = deque()
        self._replan()

    def _replan(self):
        """Continue from whatever is on screen, even halfway through a slip."""
        extra = len(self.typed) - self.pos
        end = min(len(self.target), self.pos + CHUNK)
        while end < len(self.target) and self.target[end].isalpha():
            end += 1
        fix = plan(self.target[:end], self.pos, self.settings.profile, self.rng)
        self._plan = deque([(BACK, "", 0.1)] * extra + [(a.kind, a.char, a.gap) for a in fix])

    def set_text(self, text):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        with self._io, self._cv:
            if text != self.source:
                self.source, self.status, self.locked = text, IDLE, None
                self._restart()

    def update_settings(self, settings):
        with self._io, self._cv:
            old, self.settings = self.settings, settings
            if old.profile != settings.profile:
                if self.typed or self.status == ACTIVE:
                    self._replan()
                else:
                    self._restart()
            self._cv.notify_all()

    # ---- controls -------------------------------------------------------
    def start(self, hwnd=None):
        with self._io, self._cv:
            if not self.source:
                return False
            if self.status == DONE:
                self._restart()
            self.locked = hwnd
            self.error = ""
            self.status = ACTIVE
            self._last_emit = self.clock()
            self._cv.notify_all()
            return True

    def pause(self):
        with self._cv:
            if self.status == ACTIVE:
                self.status = PAUSED
                self._queue.clear()
                self._cv.notify_all()

    def toggle(self, hwnd=None):
        self.pause() if self.status == ACTIVE else self.start(hwnd)

    def reset(self):
        with self._io, self._cv:
            self.status, self.locked, self._quiet_until = IDLE, None, 0.0
            self._restart()
            self._cv.notify_all()

    def progress(self):
        with self._cv:
            return self.pos, len(self.target)

    def upcoming(self, n=18):
        with self._cv:
            return self.target[self.pos:self.pos + n]

    # ---- targeting ------------------------------------------------------
    def in_target(self):
        hwnd, exe, ours = self.window()
        if not hwnd or ours:
            return False
        s = self.settings
        if s.app_mode != "All":
            listed = exe.lower() in {a.lower() for a in s.apps}
            if listed != (s.app_mode == "Only"):
                return False
        if s.lock_window:
            if self.locked is None:
                self.locked = hwnd
            return hwnd == self.locked
        return True

    # ---- input from the keyboard hook -----------------------------------
    def on_key(self, kind):
        """kind: 'char', 'enter' or 'back'. True means: hide this press from the app."""
        with self._cv:
            if self.status == DONE and self.clock() < self._quiet_until and self.in_target():
                self._quiet_until = self.clock() + SWALLOW_AFTER_END
                return True
            if self.status != ACTIVE or not self.in_target():
                return False
            if self.settings.drive == KEYS and len(self._queue) < MAX_QUEUE:
                self._queue.append(kind)
                self._cv.notify_all()
            return True

    # ---- output ---------------------------------------------------------
    def _send(self, kind, char):
        """Called with _io held and _cv free."""
        try:
            if kind == BACK:
                self.sender.backspace()
            elif char == "\n":
                self.sender.newline(self.settings.soft_newline)
            else:
                self.sender.char(char)
        except OSError as e:
            with self._cv:
                self.error, self.status = str(e), PAUSED
                self._queue.clear()
            return False
        return True

    def _commit(self, kind, char, planned):
        self._last_emit = self.clock()
        if kind == BACK:
            self.typed.pop()
            self.pos = min(self.pos, len(self.typed))
        else:
            if self.pos == len(self.typed) and self.pos < len(self.target) and self.target[self.pos] == char:
                self.pos += 1
            self.typed.append(char)
        if planned:
            self._plan.popleft()
        if not planned or not self._plan:
            if self.pos == len(self.typed) == len(self.target):
                self._finish()
            else:
                self._replan()

    def _finish(self):
        if self.settings.loop:
            self._restart()
            return
        self.status = DONE
        self._queue.clear()
        self._quiet_until = self.clock() + SWALLOW_AFTER_END

    def _next_wait(self):
        """Seconds until something should be sent, or None if nothing is due."""
        if self.status != ACTIVE or not self._plan:
            return None
        gap = self._plan[0][2]
        if self.settings.drive == AUTO:
            due = gap
        elif self._queue:
            # Your own rhythm leads. This only stops mashing from outrunning the WPM.
            due = min(gap, 60.0 / (self.settings.profile.wpm * 5)) * 0.6
        else:
            return None
        return max(0.0, self._last_emit + due - self.clock())

    def _choose(self):
        """What to send now: (kind, char, planned), or None. Second value: anything handled?"""
        if self.status != ACTIVE or not self._plan:
            return None, False
        if not self.in_target():
            self._queue.clear()
            return None, False
        planned = (*self._plan[0][:2], True)
        if self.settings.drive == AUTO:
            return planned, True
        if not self._queue:
            return None, False
        press = self._queue.popleft()
        if press == "back":
            natural = self.settings.backspace == "Natural" and self.typed
            return ((BACK, "", False) if natural else None), True
        if self.settings.line_sync and (planned[:2] == (CHAR, "\n")) != (press == "enter"):
            return None, True
        return planned, True

    def step(self):
        """Send one action now. Returns False if there was nothing to do."""
        with self._io:
            with self._cv:
                action, handled = self._choose()
            if action and self._send(*action[:2]):
                with self._cv:
                    self._commit(*action)
            return handled

    def run(self):
        while self._running:
            with self._cv:
                wait = self._next_wait()
                if wait is None or wait > 0:
                    self._cv.wait(0.5 if wait is None else wait)
                    continue
            if not self.step():
                time.sleep(0.05)              # auto mode, but another window has focus

    def start_thread(self):
        self._running = True
        threading.Thread(target=self.run, name="typing", daemon=True).start()

    def shutdown(self):
        with self._cv:
            self._running = False
            self.status = IDLE
            self._cv.notify_all()
