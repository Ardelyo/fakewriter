"""Remembers settings between runs. The text itself is never written to disk."""
import json
import os
from dataclasses import asdict, dataclass, field, fields

from .engine import Settings
from .humanizer import Profile

PATH = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "FakeWriter", "settings.json")


@dataclass
class Config:
    settings: Settings = field(default_factory=Settings)
    persona: str = "Everyday"
    kind: str = "Auto"              # Auto | Text | Code
    hotkey: str = "F7"
    widget: str = "Dot"             # Full | Dot | Off
    hide_window: bool = False       # hide the main window while typing
    hide_capture: bool = True      # keep our windows out of recordings


def _pick(cls, data):
    """Keep only known fields of the right type, so a damaged file cannot stop the app."""
    default, out = cls(), {}
    for f in fields(cls):
        value = data.get(f.name) if isinstance(data, dict) else None
        want = getattr(default, f.name)
        if isinstance(want, float) and isinstance(value, int) and not isinstance(value, bool):
            value = float(value)
        if type(value) is type(want):
            out[f.name] = value
    return cls(**out)


def load(path=None):
    try:
        with open(path or PATH, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return Config()
    if not isinstance(data, dict):
        return Config()
    raw = data.get("settings")
    config = _pick(Config, data)
    config.settings = _pick(Settings, raw)
    old = "preset" in data and "persona" not in data
    if old:                              # version 2: move its defaults along, keep real choices
        new = Config()
        config.persona = "Custom"
        for name, was in (("hotkey", "F12"), ("widget", "Full"), ("hide_capture", False)):
            if getattr(config, name) == was:
                setattr(config, name, getattr(new, name))
    config.settings.profile = _pick(Profile, raw.get("profile") if isinstance(raw, dict) else None)
    if old and config.settings.profile.wpm == 65:
        config.settings.profile, config.persona = Profile(), "Everyday"
    return config


def save(config, path=None):
    path = path or PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(asdict(config), fh, indent=2)
    os.replace(path + ".tmp", path)
