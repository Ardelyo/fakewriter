"""Reads what the user pasted: is it code, in which language, and where to wait.

Marks are comment lines that are never typed:

    #~ stop opening the file     wait for Continue
    #~ wrong: retrun x           type this instead of the next line, wait, then fix it
    #~ run                       wait with the keyboard free, so you can save and run
    #~ pause 2                   wait two seconds

Each language uses its own comment sign: #~  //~  /*~ */  <!--~ -->  {/*~ */}
Write #~~ to really type #~.
"""
import os
import re
import unicodedata
from dataclasses import dataclass, field

STOP, WRONG, RUN, PAUSE = "stop", "wrong", "run", "pause"
_WORDS = {"stop": STOP, "berhenti": STOP, "wrong": WRONG, "salah": WRONG,
          "run": RUN, "jalankan": RUN, "pause": PAUSE, "jeda": PAUSE}
_MARK = re.compile(r"^[ \t]*(?:#|//|/\*|<!--|\{/\*)~(?!~)[ \t]*(.*?)[ \t]*(?:\*/\}|\*/|-->)?[ \t]*$")
_ESCAPE = re.compile(r"^([ \t]*(?:#|//|/\*|<!--|\{/\*))~~(?!~)")


def fragile(c, before=""):
    """Part of an emoji or accent made of several characters. Editors differ in how much
    of it one Backspace removes, so these are never erased."""
    n = ord(c)
    return (n in (0xFE0F, 0xFE0E, 0x200D, 0x20E3) or 0x1F3FB <= n <= 0x1F3FF or 0x1F1E6 <= n <= 0x1F1FF
            or 0xE0020 <= n <= 0xE007F or before == "\u200d" or bool(unicodedata.combining(c)))


@dataclass(frozen=True)
class Stop:
    pos: int            # reached when this much of the text is on screen
    kind: str
    name: str = ""
    wrong: str = ""
    seconds: float = 0.0


@dataclass(frozen=True)
class Script:
    text: str = ""
    stops: tuple = ()
    code: bool = False
    language: str = ""
    warnings: tuple = field(default=(), compare=False)


LANGUAGES = {
    "python": ("Python", ".py .pyw"), "javascript": ("JavaScript", ".js .mjs .cjs"),
    "typescript": ("TypeScript", ".ts .mts"), "javascriptreact": ("JSX", ".jsx"),
    "typescriptreact": ("TSX", ".tsx"), "html": ("HTML", ".html .htm"), "css": ("CSS", ".css .scss .less"),
    "go": ("Go", ".go"), "java": ("Java", ".java"), "csharp": ("C#", ".cs"), "cpp": ("C++", ".cpp .cc .h .hpp"),
    "c": ("C", ".c"), "rust": ("Rust", ".rs"), "php": ("PHP", ".php"), "json": ("JSON", ".json"),
    "sql": ("SQL", ".sql"), "shellscript": ("Shell", ".sh"), "powershell": ("PowerShell", ".ps1"),
    "ruby": ("Ruby", ".rb"), "kotlin": ("Kotlin", ".kt"), "dart": ("Dart", ".dart"), "yaml": ("YAML", ".yml .yaml"),
    "lua": ("Lua", ".lua"),
}
_BY_EXTENSION = {e: k for k, (_, exts) in LANGUAGES.items() for e in exts.split()}

# (language, pattern, weight); 3 points make it code. Patterns never run across lines
# unless bounded: this runs while the user types.
_CLUES = [(lang, re.compile(rx, re.M), w) for lang, rx, w in [
    ("python", r"^[ \t]*(def \w+\(.*|class \w+(\(.*\))?):[ \t]*$", 3), ("python", r"^(from [\w.]+ )?import [\w., ]+$", 2),
    ("python", r"^[ \t]*(if|for|while|with|elif|try|else|except)\b.*:[ \t]*$", 2), ("python", r"\bself\.\w+", 1),
    ("python", r"^[ \t]*print\(.*\)$", 2),
    ("typescript", r"\b(interface|type) \w+( =)? \{", 3),
    ("typescript", r"[\w)\]]\??: (string|number|boolean|void)(\[\])?[ \t]*([;,)=}{]|$)", 3),
    ("javascript", r"^[ \t]*(export )?(const|let|var) [\w{\[][^=\n]{0,200}=", 3), ("javascript", r"\)[ \t]*=>", 1),
    ("javascript", r"\bfunction\b[^\n{]{0,200}\{|console\.log\(", 3), ("javascript", r"^import .* from ['\"]", 3),
    ("javascriptreact", r"<[A-Za-z]\w*[^<>\n]{0,200}\b(className|onClick)=", 7),
    ("html", r"<!DOCTYPE html>|</(html|body|div|head|p|ul|section)>", 5),
    ("css", r"^[ \t]*[.#@\w][^{};()=\n]{0,200}\{[ \t]*\n([ \t]*[\w-]+:[^;{\n]{1,200};)", 4),
    ("go", r"^package \w+$", 4), ("go", r"^func [\w(]|\w := ", 3),
    ("java", r"\bpublic [\w ]*class \w+[^\n]{0,200}\{|\bpublic [\w ]*(void|int|String) \w+[ \t]*[(;=]", 5),
    ("csharp", r"^using [\w.]+;$|^namespace [\w.]+[ \t]*[{;]?$", 5), ("cpp", r"^#include[ \t]*[<\"]|std::", 5),
    ("rust", r"\bfn \w+[^\n]{0,200}\{|\blet mut\b|println!\(", 5), ("php", r"<\?php", 6),
    ("sql", r"^[ \t]*(SELECT\b.+\bFROM\b|INSERT INTO|CREATE TABLE)", 4),
    ("sql", r"(?i)^[ \t]*(select\b.+(\*|,).*\bfrom\b|(select|insert into|create table|update|delete from)\b.+;[ \t]*$)", 4),
    ("json", r'^[ \t]*[\[{][ \t]*\n[ \t]*"[^"\n]+":', 4), ("shellscript", r"^#!/.*sh", 5),
]]


def detect(text, filename=""):
    """Language id, or '' for ordinary text."""
    known = _BY_EXTENSION.get(os.path.splitext(filename)[1].lower())
    if known:
        return known
    sample = re.sub(r"\n[ \t]*(?=\n)", "", text[:20000])
    score = {}
    for lang, rx, weight in _CLUES:
        hits = min(3, len(rx.findall(sample)))
        if hits:
            score[lang] = score.get(lang, 0) + weight * hits
    js = score.get("javascript", 0)
    if js:                                   # these are JavaScript with something extra
        for more in ("typescript", "javascriptreact"):
            if more in score:
                score[more] += js
    best = max(score, key=score.get, default="")
    return best if score.get(best, 0) >= 3 else ""


def parse(text, kind="Auto", filename="", stop_lines=()):
    """kind: Auto | Text | Code. stop_lines: 0-based lines to stop before."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    language = "" if kind == "Text" else detect(text, filename)
    code = kind == "Code" or (kind == "Auto" and bool(language))
    kept, stops, warnings, waiting, offset = [], [], [], [], 0
    for number, line in enumerate(text.split("\n")):
        found = _MARK.match(line)
        if found:
            stop = _read(found.group(1))
            if stop:
                if any(fragile(x) for x in stop.wrong):
                    warnings.append(f"Line {number + 1}: emoji cannot be part of a scripted mistake, so it is skipped.")
                else:
                    waiting.append(stop)
                if number in stop_lines:
                    waiting.append(Stop(0, STOP))
                continue
            warnings.append(f"Line {number + 1} looks like a mark but is not one, so it will be typed.")
        if number in stop_lines:
            waiting.append(Stop(0, STOP))
        line = _ESCAPE.sub(r"\1~", line)
        indent = len(line) - len(line.lstrip(" \t"))
        for s in waiting:
            pos = offset + indent if s.kind == WRONG else max(0, offset - 1)
            stops.append(Stop(pos, s.kind, s.name, s.wrong, s.seconds))
        waiting = []
        kept.append(line)
        offset += len(line) + 1
    target = "\n".join(kept)
    for s in waiting:
        if s.kind == WRONG:
            warnings.append("A 'wrong' mark needs a line after it.")
        else:
            stops.append(Stop(len(target), s.kind, s.name, "", s.seconds))
    stops.sort(key=lambda s: s.pos)
    return Script(target, tuple(stops), code, language if code else "", tuple(warnings))


def _read(body):
    word, _, rest = body.partition(" ")
    kind = _WORDS.get(word.rstrip(":").lower())
    rest = rest.strip()
    if kind == PAUSE:
        try:
            return Stop(0, PAUSE, seconds=min(60.0, max(0.0, float(rest.replace(",", ".") or 1))))
        except ValueError:
            return None
    if kind == WRONG:
        return Stop(0, WRONG, wrong=rest) if rest else None
    return Stop(0, kind, rest) if kind else None
