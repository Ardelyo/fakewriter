# FakeWriter

Prepare a text, then press any keys: the prepared text appears instead, one character per press, with the slips, corrections and uneven rhythm of a real person. It can also type by itself.

```
You press:   a s d f g h j k l
Appears:     T h e   q u i c k
```

Windows 10 or later, Python 3.10+. Built with CustomTkinter; everything else talks to Windows directly.

## Run

Double-click `run.bat`. The first run sets up `.venv`. Or:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Administrator rights are only needed when the *target* app itself runs as administrator.

## Use

1. Paste or open a text. **Play** previews how it will look with the current settings.
2. Click into the target window and press **F12**.
3. Type anything.

| Key | Does |
|---|---|
| F12 | Start / pause (the key can be changed) |
| Ctrl+F12 | Stop and rewind |
| Shift+F12 | Show / hide the window |

Arrows, Esc, F-keys, Shift and shortcuts such as Ctrl+C keep working and never use up text. Extra presses after the end are swallowed until you pause for about a second, so nothing stray lands in the document.

## Settings

**Rhythm.** *Your keys*: your own rhythm leads and the speed setting is only a ceiling. *Automatic*: types alone at the set WPM, corrections and pauses included. Real speed lands slightly below the setting.

**Imperfection.** Clean, Careful, Natural, Sloppy, or your own mix:

- slips: neighbouring key, swapped letters, doubled letter, skipped letter, missed capital
- noticed at once or a few letters later, then erased and retyped
- words started, deleted and started again
- slower same-finger reaches, capitals and symbols; pauses after punctuation and paragraphs; speed that drifts
- *Typos left in* keeps a few unfixed. With it at "none", the result is always exactly your text.

**Keys.** Your own Backspace really deletes, and typing continues from there (*Natural*), or is ignored (*Strict*). Use Shift+Enter for chat apps where Enter sends.

**Where.** By default typing stays in the window where it started. Apps can also be allowed or excluded by name.

**Invisibility.** Status widget as pill, dot or off; hide the main window while typing; leave FakeWriter's windows out of recordings and screen shares.

Settings are saved in `%APPDATA%\FakeWriter`. The text is not saved.

## Limits

- "Invisible" means not visible on screen. The process is listed in Task Manager, and Windows marks the keystrokes as injected, which other software can read.
- Autocorrect, auto-indent and auto-closing brackets in the target app can change the result. Turn them off there.
- Games, virtual machines and remote desktops may ignore injected keys.

## Code

```
core/humanizer.py   text -> human keystrokes (pure logic)
core/engine.py      typing session: progress, Backspace, targeting
core/win32.py       keyboard hook, key injection, window flags
core/config.py      saved settings
gui/                main window and status widget
tests/test_core.py  python -m pytest -n 4   (needs requirements-dev.txt)
tests/live_check.py real hook and keys in its own test window
```

---

## Disclaimer

FakeWriter is a technical demonstration of low-level input handling on Windows. It is provided as-is for educational and personal use. The authors do not endorse using this tool to misrepresent authorship, circumvent proctoring systems, or violate any applicable policies or laws. You are solely responsible for how you use this software.

---

## License

Released under the MIT License.
