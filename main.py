import ctypes
import os
import sys

from core import config, win32
from core.engine import Engine
from gui.main_window import MainWindow


def main():
    os.chdir(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))))
    if win32.already_running():
        ctypes.windll.user32.MessageBoxW(
            None, "FakeWriter is already running.\nLook for its green icon next to the clock.", "FakeWriter", 0x40)
        return 0
    first_run = not os.path.exists(config.PATH)
    cfg = config.load()
    engine = Engine(win32.Sender(), win32.foreground, cfg.settings, clicked=win32.clicked_window,
                    held=win32.shortcut_held)
    app = MainWindow(engine, cfg, first_run)
    hook = win32.KeyboardHook(engine, app.hotkey_pressed, cfg.hotkey)
    app.hook = hook
    hook.start()
    engine.start_thread()
    app.start_tray()
    try:
        app.mainloop()
    finally:
        hook.stop()
        engine.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
