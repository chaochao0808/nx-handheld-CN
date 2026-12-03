#!/usr/bin/env python3
"""Write the translation to-do list, with provenance.

Every English string that the sources contain but the dictionary does not cover,
deduplicated, tagged with the file and line it first came from, so the translator
knows the context (a settings row vs. a log message) instead of guessing from the
English alone.

    python tools/i18n/list_todo.py                 # everything UI-ish
    python tools/i18n/list_todo.py --dir settings  # one area
    python tools/i18n/list_todo.py --sentences     # long sentences only

Output: i18n_todo.tsv  "<file>:<line>\t<text>"
"""

import argparse
import re
import sys
from pathlib import Path

SKIP_DIRS = re.compile(
    r"[\\/](tests?|include|cores|mediaplayer|musicplayer|pico8native|prebuilts|audiomon|show2|osdmusic|osdwait|osdctl)[\\/]"
)
# One literal, or several adjacent ones: C joins "this line ends in a " +
# "continuation." into a single string at compile time, and the dictionary has to
# carry the joined sentence or it will never match.
LITERAL = re.compile(rb'"((?:\\.|[^"\\])*)"(?:\s*"((?:\\.|[^"\\])*)")*')

# Console/platform names stay English (as in NextUI-CN) and are pure noise here.
VENDOR = re.compile(
    r"^(Nintendo|Sega|Sony|Atari|NEC|SNK|Bandai|Coleco|Commodore|Microsoft|Mattel|GCE|Sharp|"
    r"Amstrad|Fairchild|Watara|Capcom|FBNeo|MAME|Sammy|Taito|Technos|Sunsoft|Jaleco|Magnavox|"
    r"Philips|Sinclair|Casio|Epoch|Bit|VTech|Entex|Emerson|GamePark|Hartung|Interton|RCA) "
)


def load_keys(path: Path):
    keys = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        i = t.find("=")
        if i > 0:
            keys.add(t[:i].strip())
    return keys


def looks_like_ui(s: str) -> bool:
    if len(s) < 3 or not re.search(r"[A-Za-z]", s):
        return False
    if re.search(r"[\\/{}<>]", s):
        return False
    if re.search(r"\.(h|c|png|txt|sh|elf|pak|json|csv|cfg|md|zip|cht)$", s):
        return False
    if re.fullmatch(r"0x[0-9A-Fa-f]{6}", s):      # palette entries
        return False
    if s.startswith("%") or re.fullmatch(r"[-A-Za-z0-9_]+=\S*", s):
        return False
    if "org." in s or "freedesktop" in s or s.startswith(("interface=", "type=", "member=")):
        return False
    if VENDOR.match(s):
        return False
    if re.fullmatch(r"[A-Z0-9_.\- ]{14,}", s):     # constants, DBus names, MACs
        return False
    if re.match(r"^[a-z_]+$", s):
        return False
    return True


def is_sentence(s: str) -> bool:
    return len(s) > 28 or bool(re.search(r"[.!?;]$", s))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--lang", default="skeleton/SYSTEM/i18n/zh_CN.lang")
    ap.add_argument("--dir", default="")
    ap.add_argument("--sentences", action="store_true", help="only long/sentence text")
    ap.add_argument("--labels", action="store_true", help="only short labels")
    ap.add_argument("--out", default="i18n_todo.tsv")
    args = ap.parse_args()

    root = Path(args.root)
    have = load_keys(root / args.lang)

    seen = {}
    piece = re.compile(rb'"(?:\\.|[^"\\])*"')
    for f in (root / "workspace/all").rglob("*.c"):
        path = str(f).replace("\\", "/")
        if SKIP_DIRS.search(path):
            continue
        if args.dir and f"/{args.dir}/" not in path:
            continue
        marker = "/workspace/"
        rel = path[path.index(marker) + 1:] if marker in path else path

        # Blank out comment and log lines, then run the join over the whole file so
        # a sentence continued on the next line comes out as one string.
        lines = f.read_bytes().split(b"\n")
        for i, line in enumerate(lines):
            if re.search(rb"LOG_(info|warn|error|debug)|\bprintf\b|^\s*(//|\*|/\*)", line):
                lines[i] = b""
        text = b"\n".join(lines)

        for m in LITERAL.finditer(text):
            raw = b""
            for p in piece.finditer(m.group(0)):
                raw += p.group(0)[1:-1]  # the bytes between the quotes
            s = raw.replace(b'\\"', b'"').decode("utf-8", "replace")
            line_no = text.count(b"\n", 0, m.start()) + 1
            if "\n" in s:
                s = s.replace("\n", "\\n")  # the dictionary escapes real newlines
            s = s.strip()
            if not looks_like_ui(s):
                continue
            if s in have or s in seen:
                continue
            if args.sentences and not is_sentence(s):
                continue
            if args.labels and is_sentence(s):
                continue
            seen[s] = f"{rel}:{line_no}"

    rows = [f"{v}\t{k}" for k, v in sorted(seen.items(), key=lambda kv: kv[1])]
    out = root / args.out
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} strings to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
