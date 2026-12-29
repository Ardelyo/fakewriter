"""Opens a separate VS Code that does not type along.

Normal VS Code adds indentation, brackets and suggestions of its own, which ruins text
that is typed key by key. This one has its own data folder, so the user's settings stay
as they are. Only the look (theme, font) is copied."""
import json
import os
import re
import shutil
import subprocess

from .config import PATH
from .script import LANGUAGES

HOME = os.path.join(os.path.dirname(PATH), "vscode")
MARK = "\u2060\u200b\u2060"          # invisible, in the window title: this is the prepared VS Code

# Editors that change what is typed unless they are set up for it
EDITORS = {"code.exe", "code - insiders.exe", "vscodium.exe", "cursor.exe", "windsurf.exe", "antigravity.exe",
           "devenv.exe", "idea64.exe", "pycharm64.exe", "webstorm64.exe", "phpstorm64.exe", "goland64.exe",
           "clion64.exe", "rider64.exe", "rustrover64.exe", "studio64.exe", "sublime_text.exe", "notepad++.exe"}

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe"}

QUIET = {
    "editor.autoIndent": "none",
    "editor.autoClosingBrackets": "never",
    "editor.autoClosingQuotes": "never",
    "editor.autoClosingComments": "never",
    "editor.autoSurround": "never",
    "editor.formatOnType": False,
    "editor.quickSuggestions": False,
    "editor.suggestOnTriggerCharacters": False,
    "editor.acceptSuggestionOnEnter": "off",
    "editor.acceptSuggestionOnCommitCharacter": False,
    "editor.tabCompletion": "off",
    "editor.inlineSuggest.enabled": False,
    "editor.parameterHints.enabled": False,
    "editor.linkedEditing": False,
    "editor.useTabStops": False,       # otherwise one Backspace removes a whole indent
    "editor.insertSpaces": False,      # a tab in the text stays a tab
    "editor.detectIndentation": False,
    "editor.trimAutoWhitespace": False,
    "html.autoClosingTags": False,
    "html.autoCreateQuotes": False,
    "javascript.autoClosingTags": False,
    "typescript.autoClosingTags": False,
    "workbench.editor.mouseBackForwardToNavigate": False,
    "workbench.startupEditor": "newUntitledFile",
    "workbench.tips.enabled": False,
    "security.workspace.trust.enabled": False,
    "extensions.ignoreRecommendations": True,
    "chat.commandCenter.enabled": False,
    "window.title": "${dirty}${activeEditorShort}${separator}${rootName}${separator}${appName}" + MARK,
}
MORE_LANGUAGES = ("scss", "less", "jsonc", "markdown", "dockerfile", "dockercompose", "makefile", "xml",
                  "vue", "svelte", "prompt", "instructions", "chatagent", "skill")
LOOK = re.compile(r"^(workbench\.(colorTheme|iconTheme|preferred\w+Theme|colorCustomizations|sideBar\.location|"
                  r"activityBar\.location)|window\.(zoomLevel|autoDetectColorScheme)|"
                  r"editor\.(font\w+|lineHeight|letterSpacing|minimap\.enabled|cursorStyle|cursorBlinking|"
                  r"tokenColorCustomizations|wordWrap|lineNumbers|tabSize))$")


def find():
    for root in (os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ.get("ProgramFiles", "")):
        path = os.path.join(root, "Microsoft VS Code", "Code.exe")
        if os.path.exists(path):
            return path
    script = shutil.which("code")
    path = os.path.join(os.path.dirname(os.path.dirname(script)), "Code.exe") if script else ""
    return path if os.path.exists(path) else None


def read_jsonc(text):
    """VS Code settings may contain comments and trailing commas."""
    out, i = [], 0
    for m in re.finditer(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', text, re.S):
        out.append(text[i:m.start()])
        if m.group().startswith('"'):
            out.append(m.group().replace(",", "\x00"))       # protect commas inside strings
        i = m.end()
    out.append(text[i:])
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(out)).replace("\x00", ","))


def look():
    """The user's own theme and font, so the prepared window does not look like a stranger's."""
    path = os.path.join(os.environ.get("APPDATA", ""), "Code", "User", "settings.json")
    try:
        with open(path, encoding="utf-8-sig") as fh:
            mine = read_jsonc(fh.read())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in mine.items() if LOOK.match(k)} if isinstance(mine, dict) else {}


def prepare(language="", home=None):
    """Write the settings; returns the data folder."""
    home = home or HOME
    user = os.path.join(home, "data", "User")
    os.makedirs(user, exist_ok=True)
    os.makedirs(os.path.join(home, "extensions"), exist_ok=True)
    settings = {**look(), **QUIET}
    # VS Code has defaults per language (YAML indents by itself) that win over plain settings
    editor = {k: v for k, v in QUIET.items() if k.startswith("editor.")}
    for name in [*LANGUAGES, *MORE_LANGUAGES]:
        settings[f"[{name}]"] = editor
    if language:
        settings["files.defaultLanguage"] = language
    with open(os.path.join(user, "settings.json"), "w", encoding="utf-8") as fh:
        json.dump(settings, fh, indent=2)
    return home


def launch(language="", files=(), home=None):
    exe = find()
    if not exe:
        raise OSError("VS Code was not found on this computer")
    home = prepare(language, home)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VSCODE_", "ELECTRON_"))}
    return subprocess.Popen(
        [exe, "--new-window", "--user-data-dir", os.path.join(home, "data"),
         "--extensions-dir", os.path.join(home, "extensions"),
         "--skip-welcome", "--skip-release-notes", *files],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x8)


def problem(exe, title):
    """Why code would come out wrong in this window, or ''."""
    if exe.lower() in EDITORS and MARK not in title:
        if exe.lower().startswith("code"):
            return "This is your normal VS Code. It adds brackets and indentation of its own, which ruins the code. " \
                   "Use the 'Set up VS Code' button and type there."
        return "This editor adds brackets and indentation of its own. Turn off auto-indent and auto-close first."
    if exe.lower() in BROWSERS:
        return "Code editors on web pages often add brackets of their own, which ruins the code. Plain text boxes are fine."
    return ""
