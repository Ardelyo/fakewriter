"""Typing session: what is on screen, what comes next, and when it is sent."""
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field, replace

from .humanizer import BACK, CHAR, FASTEST, Action, Profile, plan, with_leftovers
from .script import PAUSE, RUN, WRONG, Script, Stop, fragile

IDLE, ACTIVE, WAITING, PAUSED, DONE = "Idle", "Active", "Waiting", "Paused", "Done"
KEYS, AUTO = "Keys", "Auto"
SWALLOW_AFTER_END = 1.2   # seconds without a key press before the keyboard is yours again
CHUNK = 200               # characters planned ahead, so long texts stay instant
MAX_QUEUE = 3             # presses remembered when you are faster than the WPM limit

MOVED = "The cursor may have moved, so typing paused. Click back to the end of the typed text, then continue."
CHANGED = "The text changed, so typing starts from the beginning."
ELSEWHERE = "This is not the window where typing started. Go back to it, or use Start over."


@dataclass
class Settings:
    profile: Profile = field(default_factory=Profile)
    drive: str = KEYS            # Keys: one press, one action. Auto: types by itself
    backspace: str = "Natural"   # Natural | Strict
    line_sync: bool = False      # only Enter produces a line break
    soft_newline: bool = False   # Shift+Enter, for chat apps where Enter sends
    loop: bool = False
    lock_window: bool = True     # stay in the window where typing started
    guard: bool = True           # pause when a click or arrow key may have moved the cursor
    app_mode: str = "All"        # All | Only | Except
    apps: list = field(default_factory=list)


class Engine:
    """`sender` types; `window()` returns (window id, exe name, is_ours);
    `clicked()` returns the window that was clicked since the last call, or None;
    `held()` tells whether Ctrl, Alt or Win is down, which would turn our keys into shortcuts."""

    def __init__(self, sender, window, settings=None, rng=None, clock=time.monotonic, clicked=lambda: None,
                 held=lambda: False):
        self.sender, self.window, self.clicked, self.held = sender, window, clicked, held
        self.settings = settings or Settings()
        self.rng, self.clock = rng or random.Random(), clock
        # _io serialises everything that changes the document and is held while sending.
        # The hook thread must only ever take _cv: Windows runs the hook *inside*
        # SendInput, so a hook waiting for the sender would freeze the keyboard.
        self._io = threading.RLock()
        self._cv = threading.Condition(threading.RLock())
        self.script, self.target = Script(), ""
        self.status, self.locked, self.notice, self.stop = IDLE, None, "", None
        self._last_emit = self._quiet_until = 0.0
        self._running = self._stale = False
        self._typed_in = None                 # window that got the last keystroke
        self._restart()

    # ---- document state -------------------------------------------------
    def _restart(self):
        self._bake()
        self.typed, self.pos, self.goal = [], 0, self.target
        self._next_stop, self._extra_wait, self._rush = 0, 0.0, 0
        self.stop = self._mistake = None
        self._queue = deque()
        self._replan()

    def _bake(self):
        """Fix the target. Leftover slips change its length, so the stops move along."""
        profile, script = self.settings.profile, self.script
        if script.code or profile.leftover <= 0:
            self.target, self.stops = script.text, list(script.stops)
            return
        self.target, self.stops, at = "", [], 0
        for s in script.stops:
            self.target += with_leftovers(script.text[at:s.pos], profile, self.rng)
            self.stops.append(replace(s, pos=len(self.target)))
            at = s.pos
        self.target += with_leftovers(script.text[at:], profile, self.rng)

    def _aim(self, goal):
        """Change what should be on screen; pos is how much of it already is."""
        self.goal, self.pos = goal, 0
        for a, b in zip(self.typed, goal):
            if a != b:
                break
            self.pos += 1

    def _segment(self):
        """How far to go before something else has to happen."""
        if self.goal is not self.target:
            return len(self.goal)
        if self._next_stop < len(self.stops):
            return max(self.pos, self.stops[self._next_stop].pos)
        return len(self.target)

    def _replan(self):
        """Continue from whatever is on screen, even halfway through a slip."""
        extra = [Action(BACK, "", 0.1)] * (len(self.typed) - self.pos)
        end = segment = self._segment()
        if self.pos < self._rush:
            end = min(segment, self._rush, self.pos + CHUNK)
            steps = [Action(CHAR, c, FASTEST) for c in self.goal[self.pos:end]]
        else:
            end = min(segment, self.pos + CHUNK)
            limit = min(segment, end + 60)           # finish the word, but not a page without spaces
            while end < limit and not self.goal[end].isspace():
                end += 1
            while end < segment and self.goal[end] in " \t":
                end += 1
            profile = self.settings.profile
            if self.goal is not self.target:         # a scripted mistake is typed as written
                profile = replace(profile, error_rate=0.0, rethink=0.0)
            steps = plan(self.goal, self.pos, profile, self.rng, end, self.script.code)
        self._plan = deque(extra + steps)

    def _go_on(self):
        """Plan again, and act at once if nothing is left before the next stop or the end."""
        self._stale = False
        self._replan()
        if not self._plan and self.status in (ACTIVE, PAUSED):
            self._arrived()

    def _arrived(self):
        """Everything planned is on screen: the next chunk, a stop, or the end."""
        while self.status in (ACTIVE, PAUSED):
            if len(self.typed) != self.pos or self.pos < self._segment():
                return self._replan()
            if self.goal is not self.target:                      # the mistake is complete
                return self._wait_here(self._mistake)
            if self._next_stop < len(self.stops):
                s = self.stops[self._next_stop]
                self._next_stop += 1
                if s.kind == PAUSE:
                    self._extra_wait += s.seconds
                elif s.kind == WRONG:
                    self._mistake = s
                    self._aim(self.target[:s.pos] + s.wrong)
                else:
                    return self._wait_here(s)
                continue
            return self._finish()

    def _wait_here(self, stop):
        self.stop, self._rush = stop, 0
        self._queue.clear()
        if self.status == ACTIVE:
            self.status = WAITING
        self._plan = deque()

    def _release(self):
        """Leave a stop. After a scripted mistake this is where the fixing starts."""
        self.stop = None
        if self.goal is not self.target and self.pos == len(self.goal):
            self._aim(self.target)
        self._replan()

    def set_script(self, script):
        with self._io, self._cv:
            if script == self.script:
                return
            if self._same_start(script):             # an edit further on, or only other stops
                self.script, self.target, self.stops = script, script.text, list(script.stops)
                self.goal = self.target
                self._next_stop = sum(s.pos <= self.pos for s in self.stops)
                if self.status != WAITING:
                    self._go_on()
                self._cv.notify_all()
                return
            self.notice = CHANGED if self.typed and self.status != DONE else ""
            self.script, self.status, self.locked = script, IDLE, None
            self._quiet_until = 0.0
            self._restart()

    def _same_start(self, script):
        return (self.typed and self.status in (ACTIVE, WAITING, PAUSED) and self.goal is self.target
                and self.target == self.script.text and len(self.typed) == self.pos
                and script.code == self.script.code and len(script.text) > self.pos
                and script.text[:self.pos] == self.target[:self.pos])

    def set_text(self, text):
        self.set_script(Script(text.replace("\r\n", "\n").replace("\r", "\n")))

    def update_settings(self, settings):
        with self._io, self._cv:
            old, self.settings = self.settings, settings
            if old.profile != settings.profile:
                if self.typed or self.status != IDLE:
                    if self._plan:
                        self._go_on()
                else:
                    self._restart()
            self._cv.notify_all()

    # ---- controls -------------------------------------------------------
    def start(self, hwnd=None):
        """Start, resume, or continue from a stop."""
        with self._io, self._cv:
            if not self.target or self.status == ACTIVE:
                return False
            if self.status == DONE:
                self._restart()
                self.locked = None
            if self.typed and self.settings.lock_window and self.locked and hwnd and hwnd != self.locked:
                self.notice = ELSEWHERE
                return False
            self.locked = hwnd or self.locked
            self.notice = ""
            self.clicked()                           # forget clicks made before now
            self.status = ACTIVE
            if self.stop:
                self._release()
            if self._stale or not self._plan:
                self._go_on()
            self._last_emit = self.clock()
            self._cv.notify_all()
            return True

    def pause(self, notice=""):
        """Safe on the hook thread. The keyboard is yours again at once."""
        with self._cv:
            # after a stray click, letters already on their way must not land in the text
            self._quiet_until = self.clock() + SWALLOW_AFTER_END if notice == MOVED else 0.0
            if self.status in (ACTIVE, WAITING):
                self._stale = self._stale or self._rush > 0      # its plan is too fast to resume with
                self.status, self.notice, self._rush = PAUSED, notice, 0
                self._queue.clear()
                self._cv.notify_all()

    def toggle(self, hwnd=None):
        if self.status == ACTIVE:
            self.pause()
        else:
            self.start(hwnd)

    def finish_block(self, hwnd=None):
        """Put the rest of this block on screen now: up to a blank line or the next stop."""
        with self._io, self._cv:
            if self.status not in (ACTIVE, WAITING):
                return
            if self.status == WAITING and not self.start(hwnd):
                return
            if self.status != ACTIVE:
                return
            skip = self.pos
            while skip < len(self.goal) and self.goal[skip].isspace():
                skip += 1
            blank = self.goal.find("\n\n", skip)
            self._rush = blank if blank >= 0 else len(self.goal)
            self._go_on()
            self._cv.notify_all()

    def reset(self):
        with self._io, self._cv:
            self.status, self.locked, self.notice, self._quiet_until = IDLE, None, "", 0.0
            self._restart()
            self._cv.notify_all()

    def progress(self):
        with self._cv:
            return min(self.pos, len(self.target)), len(self.target)

    def upcoming(self, n=18):
        with self._cv:
            return self.target[self.pos:self.pos + n]

    # ---- targeting ------------------------------------------------------
    def allowed(self, exe):
        s = self.settings
        return s.app_mode == "All" or (exe.lower() in {a.lower() for a in s.apps}) == (s.app_mode == "Only")

    def in_target(self):
        hwnd, exe, ours = self.window()
        if not hwnd or ours or not self.allowed(exe):
            return False
        if self.settings.lock_window:
            if self.locked is None:
                self.locked = hwnd
            return hwnd == self.locked
        return True

    def _guarded(self):
        free = self.status == WAITING and self.stop and self.stop.kind == RUN
        return self.settings.guard and self.status in (ACTIVE, WAITING) and not free

    def check_click(self):
        """Pause if the target window was clicked. Called often, and before every keystroke."""
        with self._cv:
            hwnd = self.clicked()
            here = self.locked if self.settings.lock_window else self._typed_in or self.locked
            if hwnd and self._guarded() and hwnd == here:
                self.pause(MOVED)
                return True
            return False

    # ---- input from the keyboard hook -----------------------------------
    def on_move(self):
        """An arrow key or a shortcut that may move the cursor or change the text."""
        with self._cv:
            if self._guarded() and self.in_target():
                self.pause(MOVED)

    def on_key(self, kind):
        """kind: 'char', 'enter' or 'back'. True means: hide this press from the app."""
        with self._cv:
            if self.status in (DONE, PAUSED) and self.clock() < self._quiet_until and self.in_target():
                self._quiet_until = self.clock() + SWALLOW_AFTER_END
                return True
            if self.status == WAITING:               # keep mashing out of the document
                return self.stop.kind != RUN and self.in_target()
            if self.status != ACTIVE or not self.in_target():
                return False
            if self.settings.drive == KEYS and not self._rush and len(self._queue) < MAX_QUEUE:
                self._queue.append(kind)
                self._cv.notify_all()
            return True

    # ---- output ---------------------------------------------------------
    def _send(self, action):
        """Called with _io held and _cv free."""
        try:
            if action.kind == BACK:
                self.sender.backspace()
            elif action.char == "\n":
                self.sender.newline(self.settings.soft_newline)
            else:
                self.sender.char(action.char)
        except OSError as e:
            self.pause(str(e))
            return False
        return True

    def _commit(self, action, planned):
        self._last_emit = self.clock()
        if action.kind == BACK:
            self.typed.pop()
            self.pos = min(self.pos, len(self.typed))
        else:
            if self.pos == len(self.typed) and self.pos < len(self.goal) and self.goal[self.pos] == action.char:
                self.pos += 1
            self.typed.append(action.char)
        if self._rush and self.pos >= self._rush:
            self._rush = 0
        if not planned:
            self._replan()
        else:
            self._plan.popleft()
        if not self._plan:
            self._arrived()

    def _finish(self):
        if self.settings.loop:
            self._restart()
            self._go_on()
            return
        self.status, self._plan = DONE, deque()
        self._queue.clear()
        self._quiet_until = self.clock() + SWALLOW_AFTER_END

    @property
    def _alone(self):
        return self.settings.drive == AUTO or self._rush > 0

    def _next_wait(self):
        """Seconds until something should be sent, or None if nothing is due."""
        if self.status != ACTIVE or not self._plan:
            return None
        gap = self._plan[0].gap
        if self._alone:
            due = gap
        elif self._queue:
            # Your own rhythm leads. This only stops mashing from outrunning the WPM.
            due = min(gap, 60.0 / (self.settings.profile.wpm * 5)) * 0.6
        else:
            return None
        return max(0.0, self._last_emit + max(FASTEST, due) + self._extra_wait - self.clock())

    def _choose(self):
        """What to send now: (action, planned), or None. Second value: anything handled?"""
        if self.status != ACTIVE or not self._plan:
            return None, False
        if not self.in_target():
            self._queue.clear()
            return None, False
        if self.check_click():
            return None, True
        if self.held():
            return None, False               # wait until the shortcut is over
        self._typed_in = self.window()[0]
        self._extra_wait = 0.0
        first = self._plan[0]
        if self._alone:
            return (first, True), True
        if not self._queue:
            return None, False
        press = self._queue.popleft()
        if press == "back":
            natural = self.settings.backspace == "Natural" and self.typed \
                and not fragile(self.typed[-1], "".join(self.typed[-2:-1]))
            return ((Action(BACK), False) if natural else None), True
        if self.settings.line_sync and (first.char == "\n") != (press == "enter"):
            return None, True
        return (first, True), True

    def step(self):
        """Send one action now, with anything glued to it. False if there was nothing to do."""
        with self._io:
            with self._cv:
                chosen, handled = self._choose()
            while chosen and self._send(chosen[0]):
                with self._cv:
                    self._commit(*chosen)
                    more = chosen[1] and self._plan and self._plan[0].glue and self.status in (ACTIVE, PAUSED)
                    chosen = (self._plan[0], True) if more else None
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


__all__ = ["Engine", "Settings", "Stop", "IDLE", "ACTIVE", "WAITING", "PAUSED", "DONE", "KEYS", "AUTO"]
