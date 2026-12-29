import json
import random
import statistics

import pytest

from core import config
from core import vscode, win32
from core.engine import ACTIVE, AUTO, DONE, IDLE, PAUSED, WAITING, Engine, Settings
from core.humanizer import (BACK, CHAR, COMPOSING, KEYBOARDS, PERSONAS, Profile, duration, plan, replay,
                            with_leftovers)
from core.script import detect, parse

TEXT = ("Halo, nama saya Lio! Hello world: bookkeeper's 3 apples cost $4.50.\n\n"
        "\tÉté café naïve 😀 👨‍👩‍👧 日本語 — selesai.\nBaris TERAKHIR dengan kata panjang mempertanggungjawabkan") * 3
WILD = dict(error_rate=0.6, rethink=0.5, completion=0.9)
CODE = """import json


def load_settings(path, fallback=None):
    \"\"\"Read settings.\"\"\"
    try:
        with open(path) as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return fallback or {"items": [1, 2], "name": "x"}

func main() {
\tfor i := 0; i < 3; i++ {
\t\tload_settings(i, fallback)
\t}
}
"""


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
    p = Profile(**(WILD if seed % 2 else {}), mood=COMPOSING if seed % 3 == 0 else "Copying",
                layout=list(KEYBOARDS)[seed % 3])
    assert replay(plan(TEXT, start, p, rng), TEXT[:start]) == TEXT
    start = rng.randrange(len(CODE))
    assert replay(plan(CODE, start, p, rng, code=True), CODE[:start]) == CODE


def test_corrections_never_erase_spaces_newlines_or_emoji():
    shown = []
    for a in plan(TEXT, 0, Profile(**WILD), random.Random(4)):
        if a.kind == CHAR: shown.append(a.char)
        else: assert shown.pop().isalpha()


PROSE = "Everybody makes small mistakes when typing something longer, and most of them are fixed quickly. " * 30


@pytest.mark.parametrize("name,low,high", [("Two fingers", .075, .11), ("Everyday", .05, .07), ("Fast", .025, .045)])
def test_personas_match_the_measured_share_of_backspaces_and_speed(name, low, high):
    p = Profile(**PERSONAS[name])
    a = [x for s in range(4) for x in plan(PROSE, 0, p, random.Random(s))]
    assert low < sum(x.kind == BACK for x in a) / len(a) < high
    assert 4 * len(PROSE) / 5 / (duration(a) / 60) == pytest.approx(p.wpm, rel=0.12)


def test_noticing_a_mistake_takes_about_three_normal_keys():
    a = plan(PROSE * 3, 0, Profile(), random.Random(1))
    normal = statistics.median(y.gap for x, y in zip(a, a[1:]) if x.char.isalpha() and y.char.isalpha())
    first = statistics.mean(y.gap for x, y in zip(a, a[1:]) if y.kind == BACK and x.kind == CHAR)
    assert 2.4 < first / normal < 3.3


def test_pause_after_a_sentence_falls_after_the_space():
    a = plan("One two. " * 300, 0, Profile(error_rate=0, rethink=0), random.Random(1))
    space = statistics.median(y.gap for x, y in zip(a, a[1:]) if x.char == ".")
    letter = statistics.median(y.gap for x, y in zip(a, a[1:]) if x.char == " " and y.char == "O")
    assert letter > 1.8 * space


def test_no_errors_means_no_backspace_and_composing_deletes_more():
    def backs(**kw): return sum(a.kind == BACK for a in plan(PROSE, 0, Profile(**kw), random.Random(2)))
    assert backs(error_rate=0, rethink=0) == 0 < backs() < backs(mood=COMPOSING)


def test_code_indentation_arrives_with_the_line_break():
    a = plan(CODE, 0, Profile(error_rate=0, rethink=0, completion=0), random.Random(1), code=True)
    for x, y in zip(a, a[1:]):
        if x.char == "\n" and y.char in " \t": assert y.glue
    assert not any(y.glue for y in a if y.char not in " \t")


def test_known_names_complete_themselves():
    a = plan(CODE, 0, Profile(error_rate=0, rethink=0, completion=1), random.Random(1), code=True)
    assert any(y.glue and y.char.isalpha() for y in a)


def test_rhythm_is_uneven():
    g = [a.gap for a in plan("abcdefgh " * 100, 0, Profile(error_rate=0, rethink=0), random.Random(1))]
    assert statistics.stdev(g) / statistics.mean(g) > 0.35


def test_leftovers_only_when_asked():
    text = "beberapa kalimat panjang " * 40
    assert with_leftovers(text, Profile(), random.Random(1)) == text
    assert with_leftovers(text, Profile(leftover=0.2), random.Random(1)) != text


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
    assert r.e.status == PAUSED and r.e.notice and r.e.progress()[0] == 1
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
    c = config.Config(widget="Full"); c.settings.profile = Profile(wpm=90); c.settings.apps = ["a.exe"]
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


# ---- scripts and stops ----------------------------------------------------
MARKED = """#~ stop imports
import json
#~ wrong: x = jsn.loads(y)
x = json.loads(y)
#~~ kept
#~ pause 2
def f():
    #~ salah: retrun x
    return x
#~ run
"""


def test_marks_are_removed_and_placed():
    s = parse(MARKED)
    assert s.text == "import json\nx = json.loads(y)\n#~ kept\ndef f():\n    return x\n"
    assert [(x.kind, s.text[:x.pos].rsplit("\n", 1)[-1]) for x in s.stops] == [
        ("stop", ""), ("wrong", ""), ("pause", "#~ kept"), ("wrong", "    "), ("run", "    return x")]
    assert s.code and s.language == "python" and not s.warnings


@pytest.mark.parametrize("line", ["//~ stop a", "/*~ stop a */", "<!--~ stop a -->", "  {/*~ stop a */}", "#~ berhenti a"])
def test_every_comment_style(line):
    s = parse(f"one\n{line}\ntwo")
    assert s.text == "one\ntwo" and s.stops[0].name == "a" and s.stops[0].pos == 3


def test_unknown_marks_are_typed_and_reported():
    s = parse("#~ sotp\nx")
    assert s.text == "#~ sotp\nx" and s.warnings


def test_stops_from_line_numbers_and_crlf():
    s = parse("a\r\nb\r\nc", stop_lines={0, 2})
    assert s.text == "a\nb\nc" and [x.pos for x in s.stops] == [0, 3]


@pytest.mark.parametrize("text,lang", [
    (CODE.split("func")[0], "python"), ("const a = 1;\nconsole.log(a);", "javascript"),
    ("interface A { x: string }\nconst a: number = 1;", "typescript"),
    ("export function A() {\n  return <div className=\"a\">x</div>;\n}", "javascriptreact"),
    ("<!DOCTYPE html>\n<html></html>", "html"), (".a {\n  color: red;\n}", "css"),
    ("package main\n\nfunc main() {}", "go"), ("SELECT a FROM b", "sql"),
    ("Halo semua, saya mau cerita soal proyek ini. Import barang dari luar negeri mahal.", ""),
    ("Dear Sam,\n\nthanks for the class: it was fun.\nIf you want, we can meet.", ""), ("", "")])
def test_language_detection(text, lang):
    assert detect(text) == lang


def session(text, seed=1, **kw):
    r = Rig("", seed, **kw)
    r.e.set_script(parse(text))
    return r


@pytest.mark.parametrize("seed", range(25))
@pytest.mark.parametrize("drive", ["Keys", AUTO])
def test_marked_script_ends_exactly_with_random_backspaces(seed, drive):
    r, rng = session(MARKED * 3, seed, drive=drive, profile=Profile(**WILD)), random.Random(seed)
    waits = 0
    for n in range(20000):
        if r.e.status == DONE: break
        if r.e.status != ACTIVE:
            waits += r.e.status == WAITING
            before = str(r.screen)
            assert r.e.on_key("char") is (r.e.status == WAITING and r.e.stop.kind != "run")
            assert not r.e.step() and str(r.screen) == before
            r.e.start(1)
        elif drive == AUTO: r.e.step(); r.e.pause() if rng.random() < .02 else None
        else: r.press("back" if n < 900 and rng.random() < .3 else "char")
    assert str(r.screen) == parse(MARKED * 3).text and r.e.status == DONE and waits >= 9


def test_scripted_mistake_is_shown_then_fixed():
    r = session("a = 1\n#~ wrong: retrun a\nreturn a"); r.e.start(1)
    while r.e.status == ACTIVE: r.press()
    assert r.e.status == WAITING and str(r.screen) == "a = 1\nretrun a"
    r.e.start(1)
    while r.e.status == ACTIVE: r.press()
    assert str(r.screen) == "a = 1\nreturn a"


def test_finish_block_stops_at_a_blank_line_or_a_stop():
    r = session("ab\ncd\n\nef\n#~ stop\ngh"); r.e.start(1); r.press(); r.e.finish_block(1)
    for _ in range(4): r.e.step()
    assert str(r.screen) == "ab\ncd" and r.e.status == ACTIVE and not r.e.step()
    r.e.finish_block(1)
    while r.e.step(): pass
    assert str(r.screen) == "ab\ncd\n\nef" and r.e.status == WAITING
    r.e.finish_block(1)
    while r.e.step(): pass
    assert str(r.screen) == "ab\ncd\n\nef\ngh" and r.e.status == DONE


def test_click_or_cursor_key_pauses_before_anything_is_typed():
    r = Rig("abcdef"); clicks = []
    r.e.clicked = lambda: clicks.pop() if clicks else None
    r.e.start(1); r.press(); clicks.append(1); r.press()
    assert str(r.screen) == "a" and r.e.status == PAUSED and r.e.notice
    r.e.start(1); clicks.append(77); r.press()           # a click somewhere else does not matter
    r.e.on_move(); assert r.e.status == PAUSED
    assert r.press(); r.now += 5; assert not r.press()   # letters still on their way are hidden, later ones are not
    r.e.start(2); assert r.e.status == PAUSED            # wrong window
    r.e.start(1); r.press(); assert str(r.screen) == "abc"


def test_run_stop_frees_the_keyboard_and_the_mouse():
    r = session("a\n#~ run\nb"); r.e.start(1); r.press()
    r.e.clicked = lambda: 1
    assert r.e.status == WAITING and not r.e.check_click() and not r.e.on_key("char")


def test_leftover_typos_do_not_shift_the_stops():
    r = Rig("", 3, profile=Profile(error_rate=0, rethink=0, leftover=0.9))
    r.e.set_script(parse("beberapa kalimat panjang sekali\n#~ stop\nlanjutan kalimat berikutnya", "Text")); r.e.start(1)
    while r.e.status == ACTIVE: r.press()
    assert r.e.status == WAITING and "\n" not in str(r.screen)
    assert r.e.target[r.e.pos] == "\n"


# ---- hook and VS Code -----------------------------------------------------
def test_hook_decisions(monkeypatch):
    down, calls = set(), []
    monkeypatch.setattr(win32, "_down", lambda vk: vk in down)
    r = Rig("abcdef"); h = win32.KeyboardHook(r.e, calls.append, "F7"); r.e.start(1)
    assert h.handle(65, True) and h.handle(65, True) and h.handle(65, False) and not h.handle(65, False)
    assert len(r.e._queue) == 1                          # auto-repeat does not count
    assert not h.handle(0x1B, True) and r.e.status == ACTIVE
    down.add(0x11); assert not h.handle(ord("S"), True) and r.e.status == ACTIVE
    assert not h.handle(ord("V"), True) and r.e.status == PAUSED; down.clear()
    r.e.start(1); assert not h.handle(0x25, True) and r.e.status == PAUSED
    r.e.start(1); down.add(0x11); assert h.handle(0x76, True) and r.e.status == PAUSED and calls == ["stop"]
    h.handle(0x76, False); down.clear(); down.add(0x10); h.handle(0x76, True); h.handle(0x76, False)
    down.clear(); h.handle(0x76, True); assert calls == ["stop", "finish", "main"]
    for vk in (0x72, 0x5D): r.e.start(1); assert not h.handle(vk, True) and r.e.status == PAUSED
    r.e.start(1); assert not h.handle(0xA4, True); down.add(0x12); assert not h.handle(9, True)
    down.clear(); assert not h.handle(0xA4, False) and r.e.status == ACTIVE      # Alt+Tab
    down.add(0x12); assert not h.handle(ord("D"), True) and r.e.status == PAUSED


def test_vscode_settings_and_look(tmp_path, monkeypatch):
    user = tmp_path / "Code" / "User"; user.mkdir(parents=True)
    (user / "settings.json").write_text('''{ // mine
      "workbench.colorTheme": "Monokai, \\"x\\" // y", "editor.fontSize": 18, "editor.autoIndent": "full",
      "http.proxy": "secret", /* z */ "editor.fontFamily": "A, }B", }''')
    monkeypatch.setenv("APPDATA", str(tmp_path))
    home = vscode.prepare("python", str(tmp_path / "h"))
    s = json.load(open(home + "/data/User/settings.json", encoding="utf-8"))
    assert s["workbench.colorTheme"] == 'Monokai, "x" // y' and s["editor.fontFamily"] == "A, }B"
    assert s["editor.fontSize"] == 18 and s["editor.autoIndent"] == "none" and "http.proxy" not in s
    assert vscode.problem("Code.exe", "a.py - Visual Studio Code") and vscode.problem("idea64.exe", "x")
    assert not vscode.problem("Code.exe", "a.py" + vscode.MARK) and not vscode.problem("notepad.exe", "x")
    assert s["[yaml]"]["editor.autoIndent"] == "none" and s["[python]"]["editor.useTabStops"] is False


# ---- found in review ------------------------------------------------------
def finish(r, limit=5000):
    for _ in range(limit):
        if r.e.status != ACTIVE: return
        r.press()


@pytest.mark.parametrize("mark", ["#~ stop", "#~ wrong: xx", "#~ pause 1"])
def test_loop_with_a_mark_on_the_first_line(mark):
    r = session(mark + "\nab\ncd", loop=True); r.e.start(1)
    for _ in range(60): r.now += 2; r.press() if r.e.status == ACTIVE else r.e.start(1)
    assert str(r.screen).replace("xx", "").count("ab\ncd") > 3


@pytest.mark.parametrize("seed", range(60))
@pytest.mark.parametrize("change", ["profile", "finish"])
def test_never_stuck_when_something_changes_at_the_last_letter(seed, change):
    r = Rig("abc", seed, profile=Profile(error_rate=.9)); r.e.start(1)
    for _ in range(200):
        if r.e.pos == 3 and r.e.status == ACTIVE:
            if change == "finish": r.e.finish_block(1)
            else: r.e.update_settings(Settings(profile=Profile(wpm=40 + seed)))
            break
        if r.e.status != ACTIVE: return
        r.press()
    assert r.e.status != ACTIVE or r.e._plan
    for _ in range(20): r.e.step() or r.press()
    assert r.e.status == DONE and str(r.screen) == "abc"


def test_backspace_never_splits_an_emoji():
    r = Rig("a\u2764\ufe0f b"); r.e.start(1)
    for k in ["char"] * 3 + ["back", "char"]: r.press(k)
    assert str(r.screen) == "a\u2764\ufe0f "
    s = parse("a\n#~ wrong: x\U0001F44D\U0001F3FD\nb")
    assert not s.stops and s.warnings and s.text == "a\nb"


def test_code_slips_only_erase_plain_characters():
    line = "save(x) # \u26a0\ufe0f\n"
    for seed in range(400):
        shown = []
        for a in plan(line, 0, Profile(error_rate=.5), random.Random(seed), code=True):
            if a.kind == CHAR: shown.append(a.char)
            else: assert " " <= shown.pop() <= "~"


@pytest.mark.parametrize("text", ["\u65e5\u672c" * 25000, "a1b2;" * 20000])
def test_text_without_spaces_does_not_block_the_hook(text):
    import time
    r = Rig(text); r.e.start(1)
    for _ in range(3): r.press()
    t = time.perf_counter(); r.press("back"); r.e.finish_block(1)
    assert time.perf_counter() - t < 0.15


@pytest.mark.parametrize("text", ["\n" * 20000, " " * 20000, "<a " * 7000, "word\n" * 6000, "12\n" * 6000])
def test_detection_is_fast_on_odd_text(text):
    import time
    t = time.perf_counter(); parse(text); assert time.perf_counter() - t < 0.3


@pytest.mark.parametrize("text", [
    "Select the items you want from the menu.", "Insert into slot A the wooden peg.", "The public class was cancelled.",
    "In Kubernetes each namespace is isolated.", "Phone: number on the card", "class schedule for monday:",
    "Buah => sehat\nSayur => sehat\nPermen => tidak"])
def test_everyday_sentences_are_not_code(text):
    assert not parse(text).code


def test_tilde_rulers_stay_as_they_are():
    for line in ("#~~~~~~~~", "//~~~~~ part ~~~~~"): assert parse(line).text == line


def test_indentation_is_never_typed_space_by_space():
    text = "".join(f"{'    ' * (n % 5)}value{n} = {n}\n" for n in range(300))
    r = Rig("", profile=Profile(error_rate=0, rethink=0)); r.e.set_script(parse(text, "Code")); r.e.start(1)
    while r.e.status == ACTIVE:
        before = len(r.screen.text); r.press()
        new = r.screen.text[before:]
        assert new[0] != " " or before == 0 or r.screen.text[before - 1] not in " \n"
    assert str(r.screen) == text


def test_editing_further_on_keeps_the_place():
    r = session("one\ntwo\nthree"); r.e.start(1)
    for _ in range(5): r.press()
    r.e.pause(); r.e.set_script(parse("one\ntwo\nthree!", stop_lines={2}))
    assert r.e.status == PAUSED and r.e.pos == 5
    r.e.start(1); finish(r); assert r.e.status == WAITING and str(r.screen) == "one\ntwo"
    r.e.start(1); finish(r); assert str(r.screen) == "one\ntwo\nthree!"
    r = session("one two"); r.e.start(1); r.press(); r.press(); r.e.set_script(parse("different"))
    assert r.e.status == IDLE and r.e.notice


def test_pausing_a_finished_block_returns_to_the_normal_rhythm():
    r = Rig("word " * 100, drive=AUTO); r.e.start(1); r.e.finish_block(1); r.e.step(); r.e.pause(); r.e.start(1)
    assert statistics.mean(a.gap for a in r.e._plan) > 0.08


def test_waits_while_a_shortcut_key_is_down():
    r = Rig("abc", drive=AUTO); r.e.start(1); r.e.held = lambda: True
    assert not r.e.step() and r.e.status == ACTIVE
    r.e.held = lambda: False; assert r.e.step()


def test_click_guard_follows_the_window_when_not_locked():
    r = Rig("abcdef", lock_window=False); r.e.start(1); r.press()
    r.win = (2, "x.exe", False); r.press(); r.e.clicked = lambda: 2
    assert r.e.check_click() and r.e.status == PAUSED


def test_old_settings_get_the_new_defaults(tmp_path):
    p = tmp_path / "s.json"
    old = {"preset": "Natural", "hotkey": "F12", "widget": "Full", "hide_capture": False, "hide_window": True,
           "settings": {"loop": True, "profile": {"wpm": 65, "error_rate": 0.03}}}
    p.write_text(json.dumps(old)); c = config.load(str(p))
    assert (c.hotkey, c.widget, c.hide_capture, c.persona) == ("F7", "Dot", True, "Everyday")
    assert c.hide_window and c.settings.loop and c.settings.profile == Profile()
    old["hotkey"] = "Pause"; old["settings"]["profile"]["wpm"] = 80
    p.write_text(json.dumps(old)); c = config.load(str(p))
    assert c.hotkey == "Pause" and c.persona == "Custom" and c.settings.profile.wpm == 80
