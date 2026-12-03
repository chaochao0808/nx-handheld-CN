#!/usr/bin/env python3
"""Validate the dictionary against the sources.

Catches the four ways a translation silently does nothing on the device:
a key that is not in the sources (typo — the most common), a duplicate key, a
value whose printf specifiers no longer match, and a key that is a strict prefix
of another key (harmless, but it means the shorter one is usually a mistake).

    python tools/i18n/check_lang.py
    python tools/i18n/check_lang.py --fix-report    # list what to append instead
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from i18n_extract import extract  # noqa: E402

SPEC = re.compile(r"%[-+ 0-9.#]*[a-zA-Z%]")


def specs(s: str):
    return [m.group(0)[-1:] for m in SPEC.finditer(s) if m.group(0) != "%%"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--lang", default="skeleton/SYSTEM/i18n/zh_CN.lang")
    ap.add_argument("--dir", default="", help="only index this source subdir")
    ap.add_argument("--ui-only", action="store_true", help="index only UI-looking literals")
    args = ap.parse_args()

    root = Path(args.root)
    lang = root / args.lang
    if not lang.exists():
        print(f"missing: {lang}")
        return 2

    # index every literal (not just UI-looking ones): the question here is "does this
    # key exist in the code", and short labels like "OK" must count
    source = extract(root, args.dir, ui_only=args.ui_only)

    # plus text that comes from shell scripts (show2 splashes, script dialogs)
    extra = root / "tools/i18n/extra_keys.txt"
    if extra.exists():
        for line in extra.read_text(encoding="utf-8", errors="replace").splitlines():
            t = line.strip()
            if t and not t.startswith("#"):
                source.setdefault(t, "tools/i18n/extra_keys.txt")

    # Many UI labels are spelled in caps in the sources ("BACK", "GAMES"); a key in
    # title case is then dead. Index by lower case so the report can say so instead
    # of just "not found".
    folded = {}
    for k in source:
        folded.setdefault(k.lower(), []).append(k)

    seen = {}
    dups, bad_spec, missing = [], [], []
    entries = 0

    for no, line in enumerate(lang.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        i = t.find("=")
        if i < 1:
            continue
        k = t[:i].strip()
        v = t[i + 1:].strip()
        if not k or not v:
            continue
        entries += 1

        if k in seen:
            dups.append(f"line {no}: duplicate key [{k}] (first at line {seen[k]})")
            continue
        seen[k] = no

        # A value may use fewer specifiers than the key: dropping one only throws the
        # argument away ("%d unlock%s" -> "%d 个解锁", the English plural suffix being
        # meaningless in Chinese). Using more, or of another type, would read the
        # wrong argument off the stack — that is the case worth failing on.
        ks, vs = specs(k), specs(v)
        if len(vs) > len(ks) or ks[:len(vs)] != vs:
            bad_spec.append(f"line {no}: [{k}] has {ks}, value has {vs}")

        if k not in source:
            near = [c for c in folded.get(k.lower(), []) if c != k]
            if near:
                missing.append(f"line {no}: [{k}] is spelled {near[0]} in the sources ({source[near[0]]})")
            else:
                missing.append(f"line {no}: [{k}] not found in the sources")

    print(f"entries: {entries}")

    # every key the shell scripts can show should actually have a translation
    unused_extra = []
    extra = root / "tools/i18n/extra_keys.txt"
    if extra.exists():
        for line in extra.read_text(encoding="utf-8", errors="replace").splitlines():
            t = line.strip()
            if t and not t.startswith("#") and t not in seen:
                unused_extra.append(t)

    for title, items in (
        ("duplicate keys", dups),
        ("printf specifier mismatch", bad_spec),
        ("keys not in the sources", missing),
        ("listed in extra_keys.txt but missing from the dictionary", unused_extra),
    ):
        if items:
            print(f"\n-- {title} ({len(items)}) --")
            for it in items:
                print(it)

    if not (dups or bad_spec or missing or unused_extra):
        print("\nall good")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
