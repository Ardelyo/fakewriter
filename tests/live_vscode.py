"""Types real files into the prepared VS Code through the whole app: hook, session, slips,
random Backspaces. Compares the saved file with the source. Run by hand:

    python tests/live_vscode.py file1.py file2.go ...

Needs the keyboard focus; it stops if the VS Code window loses it."""
import ctypes, os, random, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import vscode, win32
from core.engine import ACTIVE, AUTO, DONE, IDLE, KEYS, WAITING, Engine, Settings
from core.humanizer import Profile
from core.script import parse

u, FN = win32.user32, ctypes.WINFUNCTYPE(ctypes.c_bool, win32.w.HWND, win32.w.LPARAM)
sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")


def find(part):
    hits = []
    u.EnumWindows(FN(lambda h, _: (part in win32.window_title(h) and vscode.MARK in win32.window_title(h)
                                   and hits.append(h)) or True), 0)
    return hits[0] if hits else None


def press(vk):                       # untagged: the hook sees it as a physical key
    u.keybd_event(vk, 0, 0, 0); u.keybd_event(vk, 0, 2, 0)


def main(files, drive):
    work = tempfile.mkdtemp(prefix="fw-live-"); home = os.path.join(work, "code"); good = 0
    engine = Engine(win32.Sender(), win32.foreground, clicked=win32.clicked_window, held=win32.shortcut_held)
    hook = win32.KeyboardHook(engine, lambda name: None); hook.start(); engine.start_thread()
    proc = None
    try:
        for n, source in enumerate(files):
            with open(source, encoding="utf-8", newline="") as fh:
                raw = fh.read()
            script = parse(raw, "Code", source)
            name = f"t{n:02}{os.path.splitext(source)[1]}"
            path = os.path.join(work, name); open(path, "w").close()
            if proc is None:
                proc = vscode.launch(files=[path], home=home)
            else:
                subprocess.run([vscode.find(), "--reuse-window", "--user-data-dir", os.path.join(home, "data"),
                                "--extensions-dir", os.path.join(home, "extensions"), path],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            hwnd, end = None, time.time() + 40
            while not hwnd and time.time() < end:
                time.sleep(0.2); hwnd = find(name)
            if not hwnd:
                print("no VS Code window for", name); return 1
            time.sleep(5 if n == 0 else 1.2)
            u.keybd_event(0x12, 0, 0, 0); u.SetForegroundWindow(hwnd); u.keybd_event(0x12, 0, 2, 0); time.sleep(0.3)
            win32.send([(0x1B, 0, 0), (0x1B, 0, 2)])
            win32.send([(0x11, 0, 0), (0x31, 0, 0), (0x31, 0, 2), (0x11, 0, 2)]); time.sleep(0.4)
            engine.update_settings(Settings(drive=drive, profile=Profile(wpm=1000, pauses=0)))
            engine.set_script(parse("")); engine.set_script(script); engine.start(hwnd)
            rng, t0, users = random.Random(n), time.time(), 0
            while engine.status in (ACTIVE, WAITING):
                if u.GetForegroundWindow() != hwnd:
                    print("focus lost at", engine.progress()); return 1
                if engine.status == WAITING:
                    engine.start(hwnd)
                if drive == KEYS:
                    back = rng.random() < 0.03
                    users += back; press(8 if back else 65)
                time.sleep(0.004)
            if engine.status != DONE:
                print("stopped:", engine.status, engine.notice, engine.progress()); return 1
            time.sleep(0.3)
            win32.send([(0x11, 0, 0), (0x53, 0, 0), (0x53, 0, 2), (0x11, 0, 2)])
            got, end = "", time.time() + 6
            while got != script.text and time.time() < end:
                time.sleep(0.2)
                with open(path, encoding="utf-8", newline="") as fh:
                    got = fh.read().replace("\r\n", "\n")
            same = got == script.text
            good += same
            print("EXACT " if same else "WRONG ", os.path.basename(source), f"{script.text.count(chr(10)) + 1} lines,",
                  f"{users} own Backspaces, {time.time() - t0:.0f} s", "CRLF" if "\r\n" in raw else "", "tabs" if "\t" in raw else "")
            if not same:
                at = next((i for i, (a, b) in enumerate(zip(got, script.text)) if a != b), min(len(got), len(script.text)))
                print("   first difference:", ascii(script.text[max(0, at - 30):at + 30]), "->", ascii(got[max(0, at - 30):at + 30]))
        print(f"{good} of {len(files)} exact")
        return 0 if good == len(files) else 1
    finally:
        hook.stop(); engine.shutdown()
        if proc:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        time.sleep(1); shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    auto = "--auto" in args
    sys.exit(main([a for a in args if a != "--auto"], AUTO if auto else KEYS))
