"""Real hook, real keystrokes, real window. Run by hand: python tests/live_check.py
Opens its own small window for about 20 seconds and stops if that window loses focus."""
import json, os, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import win32
from core.engine import AUTO, DONE, Engine, Settings
from core.humanizer import Profile

u = win32.user32
TARGET = '''
import tkinter as tk, sys, json, time
r = tk.Tk(); r.title("FW-TARGET"); r.geometry("520x200+80+80"); r.attributes("-topmost", True)
t = tk.Text(r, font=("Consolas", 12)); t.pack(fill="both", expand=True); log = []
def dump():
    s = t.get("1.0", "end-1c")
    if not log or log[-1][1] != s:
        log.append([time.time(), s]); json.dump(log, open(sys.argv[1], "w"))
    r.after(4, dump)
t.focus_force(); r.after(50, dump); r.after(20000, r.destroy); r.mainloop()
'''
out = os.path.join(tempfile.mkdtemp(), "o.json")
threading.Timer(50, lambda: os._exit(9)).start()


def press(vk, hold=0.02):   # untagged, so the hook sees it like a physical key
    if u.GetForegroundWindow() != hwnd:
        print("Stopped: the test window lost focus"); os._exit(3)
    u.keybd_event(vk, 0, 0, 0); time.sleep(hold); u.keybd_event(vk, 0, 2, 0); time.sleep(0.03)


def case(name, text, keys, want, **kw):
    global hwnd
    if os.path.exists(out): os.remove(out)
    p = subprocess.Popen([sys.executable, "-c", TARGET, out])
    while not os.path.exists(out): time.sleep(0.05)
    hwnd = u.FindWindowW(None, "FW-TARGET")
    u.keybd_event(0x12, 0, 0, 0); u.SetForegroundWindow(hwnd); u.keybd_event(0x12, 0, 2, 0); time.sleep(0.4)
    press(0x1B)
    kw.setdefault("profile", Profile(wpm=600, error_rate=0, rethink=0))
    e.update_settings(Settings(**kw)); e.set_text(""); e.set_text(text); e.start(hwnd)
    for k in keys: press(k)
    if kw.get("drive") == AUTO:
        while e.status != DONE and u.GetForegroundWindow() == hwnd: time.sleep(0.05)
    time.sleep(0.4)
    log = json.load(open(out)); p.kill(); p.wait(); e.reset()
    ok = log[-1][1] == want
    print("PASS" if ok else "FAIL", name, "" if ok else ascii(log[-1][1]), flush=True)
    results.append(ok)
    return log


results, hot = [], []
e = Engine(win32.Sender(), win32.foreground, clicked=win32.clicked_window, held=win32.shortcut_held)
hook = win32.KeyboardHook(e, hot.append); hook.start(); e.start_thread()
u.FindWindowW.restype = win32.w.HWND
A, BS, ESC, SHIFT, F7 = 65, 8, 0x1B, 0x10, 0x76
case("letters become the text", "The quick brown", [A] * 9, "The quick")
case("Backspace deletes and rewinds", "abcdef", [A, A, A, BS, A, A], "abcd")
case("Shift, Esc, F7 do not consume text", "abcdef", [A, SHIFT, ESC, F7, A], "ab")
case("emoji, accents, Japanese", "a\U0001F600é日", [A] * 4, "a\U0001F600é日")
case("extra presses at the end do not leak", "Hi", [A] * 8, "Hi")
case("many slips, still exact", "Hello wonderful world", [A] * 160, "Hello wonderful world",
     profile=Profile(wpm=900, error_rate=0.5, rethink=0.3))
text = "Saya mengetik kalimat ini, pelan-pelan saja. Lalu selesai."
log = case("automatic, 150 WPM", text, [], text, drive=AUTO, profile=Profile(wpm=150, error_rate=0.1, rethink=0.05))
print("     measured %.0f WPM, %d corrections" % (len(text) / 5 / ((log[-1][0] - log[1][0]) / 60),
      sum(len(b[1]) < len(a[1]) for a, b in zip(log, log[1:]))))
print("PASS" if hot == ["main"] else "FAIL", "hotkey seen once", hot)
if e.error: print("engine error:", e.error)
hook.stop(); e.shutdown(); sys.stdout.flush(); os._exit(0 if all(results) and hot == ["main"] else 1)
