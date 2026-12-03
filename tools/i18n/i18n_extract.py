#!/usr/bin/env python3
"""Pull the user-visible-ish literals out of the C sources.

One extractor for every tool here (list_todo.py, check_lang.py), because the
dictionary is keyed on the exact bytes the program sees:

  * adjacent literals are joined ("...shows a " "plain list..." is one string at
    compile time, so a key that only covers half of it never matches);
  * comment and log lines are dropped (they never reach the screen);
  * a real newline inside a literal is written as \\n, which is how the dictionary
    spells it (\n in a key is a line break, not the two characters).

Returned mapping: text -> "path:line" of its first occurrence.
"""

import re
from pathlib import Path

SKIP_DIRS = re.compile(
    r"[\\/](tests?|include|cores|mediaplayer|musicplayer|pico8native|prebuilts|audiomon|show2|osdmusic|osdwait|osdctl)[\\/]"
)

PIECE = re.compile(rb'"(?:\\.|[^"\\])*"')
JOINED = re.compile(rb'"(?:\\.|[^"\\])*"(?:\s*"(?:\\.|[^"\\])*")*')

# Console/platform names stay English, as in NextUI-CN: translating them just
# makes the lists harder to scan.
VENDOR = re.compile(
    r"^(Nintendo|Sega|Sony|Atari|NEC|SNK|Bandai|Coleco|Commodore|Microsoft|Mattel|GCE|Sharp|"
    r"Amstrad|Fairchild|Watara|Capcom|FBNeo|MAME|Sammy|Taito|Technos|Sunsoft|Jaleco|Magnavox|"
    r"Philips|Sinclair|Casio|Epoch|Bit|VTech|Entex|Emerson|GamePark|Hartung|Interton|RCA) "
)


def looks_like_ui(s: str) -> bool:
    if len(s) < 2 or not re.search(r"[A-Za-z]", s):
        return False
    if re.search(r"[\\{}<>]", s):
        return False
    # a path or URL, not a label that happens to contain a slash ("Settings | F1 / F2 Keys")
    if re.search(r"://", s) or ("/" in s and " " not in s):
        return False
    if re.search(r"\.(h|c|png|txt|sh|elf|pak|json|csv|cfg|md|zip|cht)$", s):
        return False
    if re.fullmatch(r"0x[0-9A-Fa-f]{6}", s):  # palette entry
        return False
    if s.startswith("%") or re.fullmatch(r"[-A-Za-z0-9_]+=\S*", s):
        return False
    if "org." in s or "freedesktop" in s or s.startswith(("interface=", "type=", "member=")):
        return False
    if VENDOR.match(s):
        return False
    if re.fullmatch(r"[A-Z0-9_.\- ]{14,}", s):  # constants, DBus names
        return False
    if re.match(r"^[a-z_]+$", s):
        return False
    return True


def extract(root: Path, subdir: str = "", ui_only: bool = True):
    """text -> "file:line" for every string the UI could show."""
    root = Path(root)
    found = {}
    # .h too: tab names, button hints and shortcut names live in header tables
    # (menutabs_model.h, emu_shortcuts.h), and they are shown like any other text.
    for f in (root / "workspace/all").rglob("*.[ch]"):
        path = str(f).replace("\\", "/")
        if SKIP_DIRS.search(path):
            continue
        if subdir and f"/{subdir}/" not in path:
            continue
        marker = "/workspace/"
        rel = path[path.index(marker) + 1:] if marker in path else path

        lines = f.read_bytes().split(b"\n")
        for i, line in enumerate(lines):
            if re.search(rb"LOG_(info|warn|error|debug)|\bprintf\b|^\s*(//|\*|/\*)", line):
                lines[i] = b""
        text = b"\n".join(lines)

        for m in JOINED.finditer(text):
            raw = b"".join(p.group(0)[1:-1] for p in PIECE.finditer(m.group(0)))
            s = raw.replace(b'\\"', b'"').decode("utf-8", "replace")
            if "\n" in s:
                s = s.replace("\n", "\\n")
            s = s.strip()
            if ui_only and not looks_like_ui(s):
                continue
            if s not in found:
                found[s] = f"{rel}:{text.count(chr(10).encode(), 0, m.start()) + 1}"
    return found
