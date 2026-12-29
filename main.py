import ctypes
import os
import sys

from core import config, win32
from core.engine import Engine
from gui.main_window import MainWindow


def main():
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    if win32.already_running():
        ctypes.windll.user32.MessageBoxW(
            None, "FakeWriter is already running.\nPress Shift + your hotkey (Shift+F12) to show it.", "FakeWriter", 0x40)
        return 0
    cfg = config.load()
    engine = Engine(win32.Sender(), win32.foreground, cfg.settings)
    app = MainWindow(engine, cfg)
    hook = win32.KeyboardHook(engine, app.hotkey_pressed, cfg.hotkey)
    app.hook = hook
    hook.start()
    engine.start_thread()
    try:
        app.mainloop()
    finally:
        hook.stop()
        engine.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
