# FakeWriter

Prepare a text or some code, then press any keys: the prepared text appears instead, with the slips, corrections and uneven rhythm of a real person. For tutorials, talks, lessons and film.

```
You press:   a s d f g h j k l
Appears:     T h e   q u i c k
```

Windows 10 or later, Python 3.10+.

## Run

Double-click `run.bat`. The first run sets up `.venv`. Or:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

`python build.py` makes a zip that runs without Python.

## Use

1. Paste or open a text. The line below it says what FakeWriter thinks it is and how long it takes. **Play** previews it.
2. Click into the target window and press **F7**.
3. Type anything, or set *Driven by* to *Itself*.

| Key | Does |
|---|---|
| F7 | Start, pause, continue (the key can be changed) |
| Shift+F7 | Put the rest of this block on screen now |
| Ctrl+F7 | Stop at once and give the keyboard back |

A click or arrow key in the target window pauses typing, because the cursor may have moved. Click back to the end of the typed text and press F7. A hidden window comes back through the green icon next to the clock.

## Code

Editors add indentation, brackets and suggestions of their own, which ruins code that is typed key by key. **Set up VS Code for typing code** opens a separate VS Code with those helpers off. Your own VS Code is not changed; its theme and font are copied, its extensions are not.

Line breaks bring their indentation along, thinking pauses fall at the start of a line, and names used before complete themselves now and then.

### Stops

Click a line number, and FakeWriter waits there until you press F7. Stops can also be written into the text as comments, which are never typed:

```python
#~ stop open the file
#~ wrong: with opne(path) as f:
with open(path) as f:
    data = json.load(f)
#~ run
#~ pause 2
```

| Mark | Does |
|---|---|
| `stop` | Waits for F7. The name after it is a reminder for you |
| `wrong:` | Types this instead of the next line, waits, then fixes it |
| `run` | Waits with the keyboard and mouse free, so you can save and run |
| `pause 2` | Waits two seconds |

Other languages use their own comment sign: `//~`, `/*~ */`, `<!--~ -->`, `{/*~ */}`. Plain text uses `#~`. Write `#~~` to really type `#~`. The Indonesian words `berhenti`, `salah:`, `jalankan` and `jeda` work too.

## Who is typing

| Typist | Speed | Backspace share |
|---|---|---|
| Two fingers | 25 WPM | about 9% |
| Everyday | 50 WPM | about 6% |
| Fast | 90 WPM | about 4% |

The shares, the kinds of slips and the time it takes to notice them follow published studies of typing; sources are in [docs/rencana-v3.md](docs/rencana-v3.md) (Indonesian). *Composed* adds longer pauses and second thoughts. Code comes out slower than prose at the same setting, as it does for people.

With *Typos left in text* at "none", the result is exactly your text, as long as the target app does not change it.

## Tested

| Target | Result |
|---|---|
| VS Code prepared by FakeWriter | Exact: 18 real files so far (Python, JS, TS, TSX, JSX, HTML, CSS, Go, YAML; up to 285 lines) with slips and random Backspaces |
| VS Code with normal settings | Wrong: indentation and brackets are doubled. FakeWriter warns first |
| Text box in Edge | Exact, prose and code |
| CodeMirror 6 on a web page, default settings | Wrong for code: it adds brackets. FakeWriter warns first |
| Windows Notepad | Exact, except that Notepad's own autocorrect fixes words such as "recieve" |

JetBrains, Visual Studio, Word and Google Docs are not tested.

## Limits

- "Invisible" means not visible on screen. The process is listed in Task Manager, and Windows marks the keystrokes as injected, which other software can read.
- If a projector mirrors your screen, the audience sees the status dot. Extend the screen or turn the widget off.
- FakeWriter cannot read the result back. Check the text after an interruption.
- Administrator rights are only needed when the target app itself runs as administrator.
- Settings are saved in `%APPDATA%\FakeWriter`. The text is not saved.

## Files

```
core/humanizer.py   text -> human keystrokes (pure logic)
core/script.py      language detection and stops
core/engine.py      typing session: progress, stops, Backspace, targeting
core/vscode.py      the separate VS Code
core/win32.py       keyboard hook, key injection, window flags
core/config.py      saved settings
gui/                window, line numbers, status widget, tray icon
tests/test_core.py  python -m pytest -n 4   (needs requirements-dev.txt)
tests/live_*.py     real keys in real windows, run by hand
```

---

## Disclaimer

FakeWriter is a technical demonstration of low-level input handling on Windows. It is provided as-is for educational and personal use. The authors do not endorse using this tool to misrepresent authorship, circumvent proctoring systems, or violate any applicable policies or laws. You are solely responsible for how you use this software.

---

## License

Released under the MIT License.
