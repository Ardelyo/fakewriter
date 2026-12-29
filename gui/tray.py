"""Icon next to the clock, so a hidden window can always be brought back."""
import os

import pystray
from PIL import Image


def start(on_show, on_quit):
    """Callbacks run on the tray's own thread."""
    icon = pystray.Icon(
        "FakeWriter", Image.open(os.path.join("assets", "icon.ico")), "FakeWriter",
        pystray.Menu(pystray.MenuItem("Show or hide", lambda: on_show(), default=True),
                     pystray.MenuItem("Quit", lambda: on_quit())))
    icon.run_detached()
    return icon
