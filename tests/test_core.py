import json
import random
import statistics

import pytest

from core import config
from core.engine import ACTIVE, AUTO, DONE, IDLE, PAUSED, Engine, Settings
from core.humanizer import BACK, CHAR, PRESETS, Profile, plan, replay, with_leftovers

TEXT = ("Halo, nama saya Lio! Hello world: bookkeeper's 3 apples cost $4.50.\n\n"
        "\tÉté café naïve 😀 👨‍👩‍👧 日本語 — selesai.\nBaris TERAKHIR dengan kata panjang mempertanggungjawabkan") * 3
WILD = dict(error_rate=0.6, rethink=0.5)


class Screen:
    def __init__(self): self.text, self.soft, self.fail = [], 0, False
    def char(self, c):
        if self.fail: raise OSError("refused")
        self.text.append(c)
    def newline(self, soft): self.soft += soft; self.text.append("\n")
    def backspace(self): self.text.pop()
    def __str__(self): return "".join(self.text)


class Rig:
    def __init__(self, text, seed=1, **kw):
        self.now, self.win, self.screen = 0.0, (1, "notepad.exe", False), Screen()
        profile = kw.pop("profile", Profile(error_rate=0, rethink=0))
        self.e = Engine(self.screen, lambda: self.win, Settings(profile=profile, **kw),
                        random.Random(seed), lambda: self.now)
        self.e.set_text(text)
    def press(self, kind="char"):
        hidden = self.e.on_key(kind)
        self.e.step()
        return hidden


@pytest.mark.parametrize("seed", range(150))
def test_every_plan_ends_in_the_exact_text(seed):
    rng = random.Random(seed)
    start = rng.randrange(len(TEXT))
    p = Profile(**(WILD if seed % 2 else PRESETS["Sloppy"]))
    assert replay(plan(TEXT, start, p, rng), TEXT[:start]) == TEXT


def test_corrections_never_erase_spaces_newlines_or_emoji():
    shown = []
    for a in plan(TEXT, 0, Profile(**WILD), random.Random(4)):
        if a.kind == CHAR: shown.append(a.char)
        else: assert shown.pop().isalpha()


def test_clean_makes_no_mistakes_and_sloppy_makes_more_than_careful():
    def backs(name): return sum(a.kind == BACK for a in plan(TEXT * 5, 0, Profile(**PRESETS[name]), random.Random(2)))
    assert backs("Clean") == 0 < backs("Careful") < backs("Natural") < backs("Sloppy")


@pytest.mark.parametrize("name", PRESETS)
@pytest.mark.parametrize("wpm", [30, 65, 120])
def test_wpm_setting_is_the_real_speed(name, wpm):
    text = "Saya menulis kalimat biasa, lalu berhenti sebentar. " * 30
    total = sum(a.gap for a in plan(text, 0, Profile(wpm=wpm, **PRESETS[name]), random.Random(3)))
    assert len(text) / 5 / (total / 60) == pytest.approx(wpm, rel=0.1)


def test_rhythm_is_uneven():
    g = [a.gap for a in plan("abcdefgh " * 100, 0, Profile(error_rate=0, rethink=0), random.Random(1))]
    assert statistics.stdev(g) / statistics.mean(g) > 0.4


def test_leftovers_only_when_asked():
    text = "beberapa kalimat panjang " * 40
    assert with_leftovers(text, 0, random.Random(1)) == text
    assert with_leftovers(text, 0.2, random.Random(1)) != text


@pytest.mark.parametrize("seed", range(40))
def test_random_presses_and_backspaces_still_end_in_the_text(seed):
    r, rng = Rig(TEXT, seed, profile=Profile(**WILD)), random.Random(seed)
    r.e.start()
    for n in range(20000):
        if r.e.status == DONE: break
        r.press("back" if n < 800 and rng.random() < 0.3 else "char")
    assert str(r.screen) == TEXT


def test_backspace_natural_and_strict():
    r = Rig("abcdef"); r.e.start()
    for k in ["char"] * 3 + ["back", "char"]: r.press(k)
    assert str(r.screen) == "abc"
    r = Rig("abcdef", backspace="Strict"); r.e.start()
    for k in ["char"] * 3 + ["back"]: assert r.press(k)
    assert str(r.screen) == "abc"


def test_mashing_after_the_end_is_swallowed_then_released():
    r = Rig("ab"); r.e.start()
    r.press(); r.press()
    assert r.e.status == DONE
    r.now = 1.0; assert r.press()
    r.now = 2.0; assert r.press()
    r.now = 3.5; assert not r.press()
    assert str(r.screen) == "ab"


def test_line_sync():
    r = Rig("a\nb", line_sync=True); r.e.start()
    for k in ["enter", "char", "char", "enter", "char"]: r.press(k)
    assert str(r.screen) == "a\nb"


def test_soft_newline_and_loop():
    r = Rig("a\n", soft_newline=True, loop=True); r.e.start()
    for _ in range(4): r.press()
    assert str(r.screen) == "a\na\n" and r.screen.soft == 2


def test_stays_in_locked_window_and_out_of_our_own():
    r = Rig("abc"); r.e.start(1); r.press()
    r.win = (2, "chrome.exe", False); assert not r.press()
    r.win = (1, "notepad.exe", False); r.press()
    assert str(r.screen) == "ab"
    r = Rig("abc"); r.win = (9, "python.exe", True); r.e.start()
    assert not r.press() and r.e.locked is None


@pytest.mark.parametrize("mode,exe,hit", [("Only", "NOTEPAD.EXE", True), ("Only", "x.exe", False),
                                          ("Except", "notepad.exe", False), ("Except", "x.exe", True)])
def test_app_filter(mode, exe, hit):
    r = Rig("abc", app_mode=mode, apps=["notepad.exe"]); r.win = (1, exe, False); r.e.start()
    assert r.press() is hit


def test_auto_mode_waits_for_focus_and_hides_real_keys():
    r = Rig("abc", drive=AUTO); r.e.start(1)
    assert r.e.step() and r.e.on_key("char")
    r.win = (2, "x.exe", False); assert not r.e.step()
    r.win = (1, "notepad.exe", False); r.e.step(); r.e.step()
    assert str(r.screen) == "abc" and r.e.status == DONE


def test_pause_resume_reset_and_refused_input():
    r = Rig("abcd"); r.e.start(); r.press(); r.e.toggle()
    assert r.e.status == PAUSED and not r.press()
    r.e.toggle(); r.screen.fail = True; r.press()
    assert r.e.status == PAUSED and r.e.error and r.e.progress()[0] == 1
    r.screen.fail = False; r.e.toggle(); r.press(); assert str(r.screen) == "ab"
    r.e.reset(); assert r.e.status == IDLE and r.e.progress()[0] == 0


def test_changing_the_profile_midway_keeps_the_text_right():
    r = Rig(TEXT, 5, profile=Profile(**WILD)); r.e.start()
    for n in range(20000):
        if r.e.status != ACTIVE: break
        if n % 37 == 0:
            r.e.update_settings(Settings(profile=Profile(wpm=40 + n % 50, **WILD)))
        r.press()
    assert str(r.screen) == TEXT


def test_config_round_trip_and_damaged_files(tmp_path):
    p = str(tmp_path / "d" / "s.json")
    c = config.Config(widget="Dot"); c.settings.profile.wpm = 90; c.settings.apps = ["a.exe"]
    config.save(c, p); assert config.load(p) == c
    for bad in ["", "[]", "{", '{"settings": 3}', '{"settings": {"profile": [], "loop": "x"}, "hotkey": 5}']:
        (tmp_path / "bad.json").write_text(bad)
        assert config.load(str(tmp_path / "bad.json")) == config.Config()


def test_long_text_stays_instant_and_exact():
    import time
    text = "kata demi kata mengalir. " * 8000
    r = Rig(text, profile=Profile(**WILD)); r.e.start()
    worst = 0
    for n in range(3000):
        t = time.perf_counter(); r.press("back" if n % 5 == 4 else "char"); worst = max(worst, time.perf_counter() - t)
    assert text.startswith("".join(r.e.typed[:r.e.pos])) and worst < 0.15


def test_hook_is_never_blocked_while_a_key_is_being_sent():
    """Windows calls the hook inside SendInput; if the hook had to wait, both would hang."""
    import threading
    r = Rig("abc"); r.e.start(); answered = threading.Event()
    def char(c):
        threading.Thread(target=lambda: (r.e.on_key("char"), answered.set()), daemon=True).start()
        assert answered.wait(2)
        r.screen.text.append(c)
    r.screen.char = char
    r.press()
    assert str(r.screen) == "a"
