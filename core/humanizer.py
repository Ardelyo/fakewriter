"""Turns a text into the keystrokes an imperfect person would make to write it.

Pure logic, no Windows calls. The guarantee that everything else relies on:
replaying the actions always ends in exactly the target text.
"""
import math
import random
from dataclasses import dataclass

CHAR, BACK = "char", "back"


@dataclass(frozen=True)
class Action:
    kind: str
    char: str = ""
    gap: float = 0.0  # seconds since the previous action


@dataclass
class Profile:
    wpm: int = 65             # net speed, pauses and corrections included
    error_rate: float = 0.03  # slips per letter
    rethink: float = 0.012    # chance per word of starting it, deleting it, starting over
    pauses: float = 1.0       # strength of thinking pauses (0 = none)
    leftover: float = 0.0     # chance per word of a slip that is never fixed


PRESETS = {
    "Clean": dict(error_rate=0.0, rethink=0.0, pauses=0.6, leftover=0.0),
    "Careful": dict(error_rate=0.012, rethink=0.004, pauses=1.0, leftover=0.0),
    "Natural": dict(error_rate=0.03, rethink=0.012, pauses=1.0, leftover=0.0),
    "Sloppy": dict(error_rate=0.07, rethink=0.025, pauses=1.3, leftover=0.0),
}

NEIGHBOURS = {
    "a": "qwsz", "b": "vghn", "c": "xdfv", "d": "serfcx", "e": "wsdr", "f": "drtgvc",
    "g": "ftyhbv", "h": "gyujnb", "i": "ujko", "j": "huikmn", "k": "jiolm", "l": "kop",
    "m": "njk", "n": "bhjm", "o": "iklp", "p": "ol", "q": "wa", "r": "edft",
    "s": "awedxz", "t": "rfgy", "u": "yhji", "v": "cfgb", "w": "qase", "x": "zsdc",
    "y": "tghu", "z": "asx",
}
# finger 0-3 = left little..index, 4-7 = right index..little
FINGER = {}
for _finger, _keys in enumerate(["qaz1", "wsx2", "edc3", "rfvtgb45", "yhnujm67", "ik,8", "ol.9", "p;/0-'"]):
    for _k in _keys:
        FINGER[_k] = _finger

SLIPS = [("neighbour", 45), ("swap", 20), ("double", 12), ("omit", 15), ("case", 8)]


def _letter(c):
    """Letters we may safely mistype: one code unit, erased by one Backspace."""
    return c.isalpha() and ord(c) < 0x250


def _like(new, old):
    return new.upper() if old.isupper() else new


def _slip(text, i, rng):
    """Return (wrong text, number of source characters it replaces), or None."""
    c = text[i]
    nxt = text[i + 1] if i + 1 < len(text) else ""
    kind = rng.choices([s[0] for s in SLIPS], [s[1] for s in SLIPS])[0]
    if kind == "case":
        return (c.lower(), 1) if c.isupper() else None
    if kind == "swap" and nxt and _letter(nxt) and nxt.lower() != c.lower():
        return _like(nxt.lower(), c) + _like(c.lower(), nxt), 2
    if kind == "double":
        return c + c.lower(), 1
    if kind == "omit" and nxt and _letter(nxt):
        return "", 1
    if c.lower() in NEIGHBOURS:
        return _like(rng.choice(NEIGHBOURS[c.lower()]), c), 1
    return None


def with_leftovers(text, rate, rng):
    """Bake in a few slips that will not be corrected (off unless asked for)."""
    if rate <= 0:
        return text
    out, i = [], 0
    while i < len(text):
        j = i
        while j < len(text) and _letter(text[j]):
            j += 1
        if j - i >= 4 and rng.random() < rate:
            k = rng.randrange(i + 1, j - 1)
            slip = _slip(text[:j], k, rng)
            if slip:
                out.append(text[i:k] + slip[0] + text[k + slip[1]:j])
                i = j
                continue
        if j == i:
            j += 1
        out.append(text[i:j])
        i = j
    return "".join(out)


def _common(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


class _Timing:
    def __init__(self, profile, rng):
        self.p, self.rng = profile, rng
        self.base = 60.0 / (max(5, profile.wpm) * 5)
        self.drift = 0.0     # slow wander: people speed up and slow down
        self.prev = ""

    def char(self, c):
        r, prev = self.rng, self.prev
        self.drift = 0.93 * self.drift + r.gauss(0, 0.05)
        g = self.base * math.exp(self.drift + r.gauss(0, 0.25))
        a, b = FINGER.get(prev.lower()), FINGER.get(c.lower())
        if a is not None and b is not None:
            if prev.lower() == c.lower():
                g *= 0.8
            elif a == b:
                g *= 1.3                      # same finger has to travel
            elif (a < 4) != (b < 4):
                g *= 0.85                     # hands alternate
        if c.isupper() or (not c.isalnum() and c not in " ,.\n'-"):
            g *= 1.35                         # Shift and symbol reach
        elif c.isdigit():
            g *= 1.2
        g += self.p.pauses * self._pause(prev)
        self.prev = c
        return g

    def _pause(self, prev):
        r = self.rng
        if prev in (" ", "\t"):
            return self.base * r.uniform(0.1, 0.9) + (r.lognormvariate(-0.5, 0.5) if r.random() < 0.05 else 0)
        if prev and prev in ",;:":
            return r.uniform(0.08, 0.35)
        if prev and prev in ".!?":
            return r.uniform(0.3, 1.0)
        if prev == "\n":
            return r.uniform(0.5, 1.6)
        return 0.0

    def back(self, first):
        self.prev = ""
        if first:                             # the moment of noticing
            return self.rng.uniform(0.18, 0.5)
        return max(0.045, self.base * self.rng.uniform(0.45, 0.75))


def plan(text, start, profile, rng=None):
    """Actions that take a document from text[:start] to text."""
    rng = rng or random.Random()
    t = _Timing(profile, rng)
    t.prev = text[start - 1] if start else ""
    out, i, clean_until = [], start, start

    def type_(s):
        for c in s:
            out.append(Action(CHAR, c, t.char(c)))

    def erase(n):
        for k in range(n):
            out.append(Action(BACK, "", t.back(k == 0)))

    while i < len(text):
        c = text[i]
        if i >= clean_until and _letter(c):
            end = i
            while end < len(text) and _letter(text[end]):
                end += 1
            at_start = i == 0 or not _letter(text[i - 1])
            if at_start and end - i >= 5 and rng.random() < profile.rethink:
                n = rng.randint(2, end - i - 1)
                type_(text[i:i + n])
                erase(n)
                clean_until = end
                continue
            if rng.random() < profile.error_rate:
                slip = _slip(text, i, rng)
                if slip:
                    wrong, used = slip
                    # Keep going for a few letters before noticing, but never past the
                    # word: autocorrect fires on the space and would break the count.
                    late = min(rng.choices([0, 1, 2, 3, 5], [45, 25, 15, 9, 6])[0], end - i - used)
                    if not wrong:
                        late = max(late, 1)
                    seen = wrong + text[i + used:i + used + late]
                    good = _common(seen, text[i:])
                    if good < len(seen):
                        type_(seen)
                        erase(len(seen) - good)
                        clean_until = max(i + good + 1, i + used)
                        i += good
                        continue
        type_(c)
        i += 1
    return _calibrate(out, len(text) - start, profile)


def _calibrate(actions, chars, profile):
    """Scale so that the WPM setting is the speed you actually get."""
    total = sum(a.gap for a in actions)
    if not total:
        return actions
    want = chars * 60.0 / (max(5, profile.wpm) * 5)
    k = min(1.6, max(0.45, want / total))
    return [Action(a.kind, a.char, a.gap * k) for a in actions]


def replay(actions, start=""):
    out = list(start)
    for a in actions:
        out.append(a.char) if a.kind == CHAR else out.pop()
    return "".join(out)
