"""Turns a text into the keystrokes an imperfect person would make to write it.

Pure logic, no Windows calls. The guarantee that everything else relies on:
replaying the actions always ends in exactly the target text.

Numbers marked [n] come from the studies listed in docs/rencana-v3.md.
The rest are design choices.
"""
import math
import random
from dataclasses import dataclass, replace
from functools import lru_cache

CHAR, BACK = "char", "back"
COPYING, COMPOSING = "Copying", "Composing"
MIN_GAP = 0.045          # soft floor for one finger movement
FASTEST = 0.012          # editors drop behind below this


@dataclass(frozen=True)
class Action:
    kind: str
    char: str = ""
    gap: float = 0.0     # seconds since the previous action
    glue: bool = False   # sent together with the previous action (indentation, completion)


@dataclass(frozen=True)
class Profile:
    wpm: int = 50             # speed of plain copying, corrections included
    error_rate: float = 0.05  # slips per letter
    rethink: float = 0.012    # chance per word of starting it, deleting it, starting over
    pauses: float = 1.0       # strength of thinking pauses (0 = none)
    leftover: float = 0.0     # chance per word of a slip that is never fixed
    mood: str = COPYING
    completion: float = 0.3   # code: chance that a known long name completes itself
    layout: str = "QWERTY"


# Speed and mistakes belong together: slow typists correct 9% of their keys, fast ones 3.4% [1]
PERSONAS = {
    "Two fingers": dict(wpm=25, error_rate=0.08, rethink=0.012),
    "Everyday": dict(wpm=50, error_rate=0.05, rethink=0.012),
    "Fast": dict(wpm=90, error_rate=0.027, rethink=0.008),
}

# ---- the keyboard ---------------------------------------------------------
LAYOUTS = {
    "QWERTY": ("qwertyuiop", "asdfghjkl", "zxcvbnm"),
    "QWERTZ": ("qwertzuiop", "asdfghjkl", "yxcvbnm"),
    "AZERTY": ("azertyuiop", "qsdfghjklm", "wxcvbn"),
}
_FINGER = [0, 1, 2, 3, 3, 4, 4, 5, 6, 7]      # by column; 0-3 left hand, 4-7 right hand


class Keyboard:
    def __init__(self, rows):
        self.finger, self.row, self.column, self.diagonal, self.mirror = {}, {}, {}, {}, {}
        at = {(r, c): k for r, row in enumerate(rows) for c, k in enumerate(row)}
        for (r, c), k in at.items():
            self.finger[k] = _FINGER[c]
            near = lambda *spots: [at[s] for s in spots if s in at]
            self.row[k] = near((r, c - 1), (r, c + 1))
            self.column[k] = near((r - 1, c), (r + 1, c))
            self.diagonal[k] = near((r - 1, c + 1), (r + 1, c - 1))
            self.mirror[k] = near((r, 9 - c))
        for c, digit in enumerate("1234567890"):
            self.finger[digit] = _FINGER[c]

    def neighbours(self, k):
        return self.row[k] + self.column[k] + self.diagonal[k]

    def wrong(self, k, rng):
        """Same row 43%, same column 15%, mirror key of the other hand 10% [2]."""
        pools = [(self.row[k], 50), (self.column[k], 17), (self.mirror[k], 11), (self.diagonal[k], 22)]
        pools = [(p, w) for p, w in pools if p]
        return rng.choice(rng.choices([p for p, _ in pools], [w for _, w in pools])[0])

    def right_hand(self, c):
        return self.finger.get(c.lower(), 7) > 3


KEYBOARDS = {name: Keyboard(rows) for name, rows in LAYOUTS.items()}


def _keyboard(profile):
    return KEYBOARDS.get(profile.layout, KEYBOARDS["QWERTY"])


def _letter(c):
    """Letters we may safely mistype: one code unit, erased by one Backspace."""
    return c.isalpha() and ord(c) < 0x250


def _skill(wpm):
    return min(1.0, max(0.0, (wpm - 25) / 65))       # 0 at 25 WPM, 1 at 90


def _mix(low, high, s):
    return low + (high - low) * s


# ---- mistakes -------------------------------------------------------------
@dataclass(frozen=True)
class Slip:
    kind: str
    wrong: str      # what is typed instead
    used: int       # how many source characters that covers


def _like(new, old):
    return new.upper() if old.isupper() else new.lower()


def _slip(text, i, profile, rng, first):
    c, nxt = text[i], text[i + 1] if i + 1 < len(text) else ""
    k = _keyboard(profile)
    s = _skill(profile.wpm)
    # wrong / skipped / extra letter: 64/22/14 for slow, 46/27/27 for fast typists [1]
    kind = rng.choices(["wrong", "omit", "extra", "swap"],
                       [_mix(60, 43, s), _mix(20, 25, s), _mix(13, 25, s), 7])[0]
    pair = bool(nxt) and _letter(nxt)
    if kind == "swap" and pair and nxt.lower() != c.lower():
        if k.right_hand(c) != k.right_hand(nxt) or rng.random() < 0.1:    # mostly between hands [2]
            return Slip(kind, _like(nxt, c) + _like(c, nxt), 2)
    if kind == "omit" and pair and (not first or rng.random() < 0.2):     # rare on the first letter [2]
        return Slip(kind, "", 1)
    known = c.lower() in k.finger
    if kind == "extra":
        if not known or rng.random() < 0.2:
            return Slip(kind, c + c.lower(), 1)
        other = rng.choice(k.neighbours(c.lower()))
        return Slip(kind, c + other if first or rng.random() < 0.5 else other + c, 1)
    if known:
        return Slip("wrong", _like(k.wrong(c.lower(), rng), c), 1)
    return None


def with_leftovers(text, profile, rng):
    """Bake in a few slips that will not be corrected (off unless asked for)."""
    if profile.leftover <= 0:
        return text
    out, i = [], 0
    while i < len(text):
        j = i
        while j < len(text) and _letter(text[j]):
            j += 1
        if j - i >= 4 and rng.random() < profile.leftover:
            k = rng.randrange(i + 1, j - 1)
            slip = _slip(text[:j], k, profile, rng, False)
            if slip:
                out.append(text[i:k] + slip.wrong + text[k + slip.used:j])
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


# ---- rhythm ---------------------------------------------------------------
FREQUENT = set("th he in er an re on at en nd ng ka an me di ya ga la ma te se ar ra al is it es st".split())
OPENERS, CLOSERS = "([{", ")]}"
BLOCK_WORDS = ("def ", "class ", "function ", "func ", "for ", "while ", "if ", "return ", "export ", "import ",
               "async ", "public ", "private ", "switch ", "try", "fn ", "struct ", "interface ", "type ")


def _kind(c):
    if c.isalpha() or c == "_":
        return "letter"
    if c.isdigit():
        return "digit"
    return "space" if c.isspace() else "symbol"


class _Timing:
    """`motor` scales with the typing speed, `think` stays in real seconds."""

    def __init__(self, profile, rng, code, prev="", scale=1.0):
        self.p, self.rng, self.code = profile, rng, code
        self.k, self.s = _keyboard(profile), _skill(profile.wpm)
        self.base = 60.0 / (max(5, profile.wpm) * 5) * scale
        self.sigma = _mix(0.36, 0.22, self.s)        # skilled typists are steadier
        self.drift = 0.0                             # slow wander: people speed up and slow down
        self.prev = prev[-1:]
        stripped = prev.rstrip(" ")
        self.mark = stripped[-1:]                    # last character that was not a space
        self.after_erase = False
        self.motor = self.think = 0.0

    def _noise(self, sigma=None):
        return math.exp(self.rng.gauss(0, self.sigma if sigma is None else sigma))

    def _emit(self, motor, think=0.0):
        self.motor += motor
        self.think += think
        return max(MIN_GAP, motor) + think

    def char(self, c, factor=1.0, line="", hard=1.0):
        r, prev = self.rng, self.prev
        self.drift = 0.93 * self.drift + r.gauss(0, 0.05)
        m = self.base * math.exp(self.drift) * self._noise() * factor * hard
        a, b = self.k.finger.get(prev.lower()), self.k.finger.get(c.lower())
        if a is not None and b is not None:
            if prev.lower() == c.lower():
                m *= _mix(0.6, 1.2, self.s)          # easy for slow typists, slow for fast ones [1]
            elif a == b:
                m *= 1.22
            elif (a < 4) != (b < 4):
                m *= _mix(1.05, 0.9, self.s)
            if (prev + c).lower() in FREQUENT:
                m *= 0.9
        if c.isupper():
            m *= 1.6                                 # Shift first
        if self.after_erase:
            m *= 1.7 if self.k.right_hand(c) else 1.0  # the hand comes back from Backspace [3]
            self.after_erase = False
        think = self._code(c, line) if self.code else self._prose(c)
        if self.code and prev:
            x, y = _kind(prev), _kind(c)
            if x != y:
                m *= 1.5 if "space" in (x, y) else 1.9   # changing character class is slow [5]
            elif x == "symbol":
                m *= 1.13
        elif not self.code and _kind(c) == "symbol" and c not in ",.'-":
            m *= 1.5
        self.prev = c
        if not c.isspace() or c == "\n":
            self.mark = c
        return self._emit(m, think * self.p.pauses)

    def _draw(self, median, sigma=0.5, cap=6.0):
        return min(cap, median * self._noise(sigma))

    def _prose(self, c):
        """Pauses fall before the first letter of the next word, never before the space [4]."""
        r = self.rng
        composing = self.p.mood == COMPOSING
        if c.isspace():
            return 0.0
        if self.prev == "\n":
            return self._draw(2.2) if composing else self._draw(0.7)
        if self.prev in (" ", "\t"):
            if self.mark and self.mark in ".!?":
                if composing:
                    return self._draw(2.0) if r.random() < 0.5 else self._draw(0.25)
                return self._draw(0.35)
            if self.mark and self.mark in ",;:":
                return self._draw(0.12)
            if composing:
                return self._draw(0.35, 0.7) if r.random() < 0.34 else 0.0
            return self.base * 0.25 + (self._draw(0.45) if r.random() < 0.04 else 0.0)
        if composing and r.random() < 0.06:
            return self._draw(0.14)
        return 0.0

    def _code(self, c, line):
        """Thinking happens at the start of a line and after an opening bracket."""
        r = self.rng
        if c.isspace():
            return 0.0
        if line:
            if line.startswith(BLOCK_WORDS):
                return self._draw(0.9, 0.55)
            return self._draw(0.45, 0.6)
        if self.prev and self.prev in OPENERS and c not in CLOSERS and r.random() < 0.35:
            return self._draw(0.25)
        return 0.0

    def erase(self, n):
        """Gaps for a run of Backspaces: a moment to notice, then taps, or a held key."""
        self.prev, self.after_erase = "", True
        out = [self._emit(self.base * 2.35 * self._noise(0.3), 0.04)]     # 2.7-2.9 normal keys [3]
        held = n >= 6 and self.rng.random() < 0.7
        for i in range(1, n):
            if held:
                out.append(self._emit(0.0, 0.45) if i == 1 else 0.034)
            else:
                out.append(self._emit(self.base * 0.85 * self._noise(0.2)))
        return out


# ---- planning -------------------------------------------------------------
def _hard(word):
    """Letter strings nobody has practised (passwords, codes) are typed far more slowly."""
    letters = [c for c in word.lower() if c.isalpha()]
    odd = len(letters) >= 5 and not any(c in "aeiouy" for c in letters) and len(set(letters)) > 3
    mixed = len(word) >= 6 and sum(c.isdigit() for c in word) >= 2 and len(letters) >= 3
    return 1.6 if odd or mixed else 1.0


def plan(text, start, profile, rng=None, end=None, code=False, scale=None, timing=None):
    """Actions that take a document from text[:start] to text[:end]."""
    rng = rng or random.Random()
    end = len(text) if end is None else end
    if scale is None:
        scale = _scale(profile)
    t = timing or _Timing(profile, rng, code, text[max(0, start - 40):start], scale)
    out, i, clean_until, hard = [], start, start, 1.0
    blank = text[text.rfind("\n", 0, start) + 1:start].strip(" \t") == ""    # nothing on this line yet
    thought = -1                                     # line start whose thinking pause is spent
    # writing while thinking means more second thoughts [4], and code is corrected more than prose [6]
    composing = not code and profile.mood == COMPOSING
    errors = min(0.9, profile.error_rate * (1.9 if code else 1.0))
    rethink = min(0.9, profile.rethink * (6 if composing else 3 if code else 1))

    def type_(s, first=1.0, line=""):
        for n, c in enumerate(s):
            out.append(Action(CHAR, c, t.char(c, first if n == 0 else 1.0, line if n == 0 else "", hard)))

    def erase(n):
        out.extend(Action(BACK, "", g) for g in t.erase(n))

    while i < end:
        c = text[i]
        if code and (c == "\n" or (i == start and c in " \t" and blank)):
            # the line break and the indentation arrive together, as an editor would do it
            j = i + (c == "\n")
            while j < end and text[j] in " \t":
                j += 1
            out.append(Action(CHAR, c, t.char(c)))
            out.extend(Action(CHAR, x, 0.0, True) for x in text[i + 1:j])
            i, blank = j, True
            continue
        line = ""
        if code and blank and thought != i and c not in " \t":
            line, thought = text[i:i + 20], i
        if c not in " \t":
            blank = False
        in_word = _letter(c) or (code and c == "_")
        at_start = i == 0 or not (_letter(text[i - 1]) or text[i - 1].isdigit() or (code and text[i - 1] == "_"))
        if in_word and at_start:
            j = i
            while j < end and (_letter(text[j]) or text[j].isdigit() or (code and text[j] == "_")):
                j += 1
            hard = _hard(text[i:j])
            if code and j - i >= 7 and i >= clean_until and rng.random() < profile.completion \
                    and _seen_before(text, i, j):
                n = rng.randint(2, 4)
                type_(text[i:i + n], line=line)
                out.append(Action(CHAR, text[i + n], t.char(text[i + n], 1.8)))
                out.extend(Action(CHAR, x, 0.0, True) for x in text[i + n + 1:j])
                t.prev = text[j - 1]
                i = j
                continue
        elif not in_word and not c.isdigit():
            hard = 1.0
        if i >= clean_until and _letter(c):
            stop = i
            while stop < end and _letter(text[stop]):
                stop += 1
            if at_start and stop - i >= 5 and rng.random() < rethink:
                false = _false_start(text, i, stop, end, profile, rng, code)
                type_(false, line=line)
                erase(len(false))
                clean_until = stop
                continue
            if rng.random() < errors:
                slip = _slip(text[:end], i, profile, rng, at_start)
                if slip:
                    # Noticed after 0, 1, 2, 3 or more letters [3], but never past the word:
                    # autocorrect fires on the space and would break the count.
                    late = min(rng.choices([0, 1, 2, 3, 5], [46, 27, 12, 8, 7])[0], stop - i - slip.used)
                    if not slip.wrong:
                        late = max(late, 1)
                    tail = text[i + slip.used:i + slip.used + late]
                    seen = slip.wrong + tail
                    good = _common(seen, text[i:end])
                    if good < len(seen):
                        _type_slip(slip, tail, type_, out, t, rng, line)
                        erase(len(seen) - good)
                        clean_until = max(i + good + 1, i + slip.used)
                        i += good
                        continue
        elif code and c in ")]}\"'" and i >= clean_until and rng.random() < errors:
            # a forgotten closer, noticed at the end of a short rest of the line
            stop = text.find("\n", i, end)
            rest = text[i + 1:stop if stop >= 0 else end]
            if 1 <= len(rest) <= 5 and all(" " <= x <= "~" for x in rest):
                good = _common(rest, text[i:end])
                if good < len(rest):
                    type_(rest)
                    erase(len(rest) - good)
                    clean_until = i + 1 + len(rest)
                    i += good
                    continue
        type_(c, line=line)
        i += 1
    return out


def _type_slip(slip, tail, type_, out, t, rng, line):
    if slip.kind == "extra":
        type_(slip.wrong[0], line=line)
        type_(slip.wrong[1:], 0.25 if rng.random() < 0.4 else 0.75)     # often one finger, two keys
        type_(tail)
    elif slip.kind == "omit":
        type_(tail, 1.5, line)
    elif slip.kind == "swap":
        type_(slip.wrong[0], line=line)
        type_(slip.wrong[1:], 0.77)
        type_(tail, 1.33)
    else:
        type_(slip.wrong, 1.3, line)                                    # the wrong key is slower [3]
        type_(tail)


def _seen_before(text, i, j):
    word, at = text[i:j], text.find(text[i:j], 0, i)
    while at >= 0:
        around = text[at - 1:at] + text[at + len(word):at + len(word) + 1]
        if not any(x.isalnum() or x == "_" for x in around):
            return True
        at = text.find(word, at + 1, i)
    return False


def _false_start(text, i, stop, end, profile, rng, code):
    """The beginning of this word, or, when composing, a phrase that belongs further on."""
    if not code and profile.mood == COMPOSING and rng.random() < 0.35:
        line = text.find("\n", stop, end)
        words = text[stop:line if line >= 0 else end].split(" ")[1:7]
        if len(words) >= 4:
            at = rng.randint(1, len(words) - 2)
            phrase = " ".join(words[at:at + 2])
            # plain words only, so that nothing in the target app rewrites them
            if phrase.replace(" ", "").isalpha() and all(_letter(x) for x in phrase if x != " "):
                return phrase
    return text[i:i + rng.randint(2, stop - i - 1)]


# ---- speed ----------------------------------------------------------------
_REFERENCE = ("The morning was quiet, so we walked along the river and talked about the plan. "
              "Nobody knew how long it would take. Later that week, after a few more tries, "
              "everything finally started to work the way we had imagined it. ") * 3


@lru_cache(maxsize=256)
def _scale(profile):
    """Factor on the motor speed that makes plain copying land on the chosen WPM.

    Found once per profile. Composing and code use the same hands, so they come out
    slower, as they do for people."""
    p = replace(profile, mood=COPYING, leftover=0.0)
    motor = think = 0.0
    for seed in range(4):
        rng = random.Random(seed)
        t = _Timing(p, rng, False)
        plan(_REFERENCE, 0, p, rng, scale=1.0, timing=t)
        motor += t.motor
        think += t.think
    want = 4 * len(_REFERENCE) * 60.0 / (max(5, p.wpm) * 5)
    return min(1.6, max(0.35, (want - think) / motor))


def duration(actions):
    return sum(a.gap for a in actions)


def replay(actions, start=""):
    out = list(start)
    for a in actions:
        out.append(a.char) if a.kind == CHAR else out.pop()
    return "".join(out)
