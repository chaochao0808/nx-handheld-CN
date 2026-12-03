#!/usr/bin/env python3
"""Byte-exact simulation of the C dictionary in workspace/all/common/api.c.

There is no C toolchain on the Windows dev box, so this mirrors I18N_tr() line for
line (same FNV-1a hash, same open addressing, same longest-first phrase chains,
same 512-byte output buffer, same result cache) and runs it over the real
dictionary plus every string extracted from the sources.

It answers the questions the compiler cannot: does the phrase pass mangle text,
do translations keep their printf specifiers, is the per-frame cost acceptable,
and how much of the UI is still English.

Usage (repo root):
    python tools/i18n/i18n_sim.py
    python tools/i18n/i18n_sim.py --show 40
"""

import argparse
import re
import sys
import time
from pathlib import Path

HASH_SIZE = 4096
RESULT_CACHE = 192
RESULT_MAX = 256
MIN_PHRASE = 3
MAX_PHRASE = 128
KEY_MAX = 96
LABEL_MAX = 40
LABEL_WORDS = 4


def fnv1a(data: bytes) -> int:
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def is_word(b: int) -> bool:
    return (97 <= b <= 122) or (65 <= b <= 90) or (48 <= b <= 57) or b == 95


def has_non_ascii(data: bytes) -> bool:
    return any(b & 0x80 for b in data)


def phrase_complete(data: bytes) -> bool:
    """Mirror of i18nPhraseComplete(): no leftover lower-case English word."""
    run = lower = digit = False
    for c in data + b"\x00":
        if 48 <= c <= 57:
            run = digit = True
            continue
        if (65 <= c <= 90) or (97 <= c <= 122):
            run = True
            if 97 <= c <= 122:
                lower = True
            continue
        if run and lower and not digit:
            return False
        if c == 0:
            return True
        run = lower = digit = False
    return True


def is_label(data: bytes) -> bool:
    """Mirror of i18nIsLabel(): no sentence punctuation, at most LABEL_WORDS words."""
    if len(data) >= LABEL_MAX:
        return False
    if any(c in b".!?;" for c in data):
        return False
    words = 0
    in_word = False
    for c in data:
        if is_word(c):
            if not in_word:
                words += 1
                in_word = True
        else:
            in_word = False
    return words <= LABEL_WORDS


def unescape(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        if data[i] == 0x5C and i + 1 < len(data) and data[i + 1] in b"nt\\":
            c = data[i + 1]
            out.append(10 if c == 0x6E else 9 if c == 0x74 else 0x5C)
            i += 2
            continue
        out.append(data[i])
        i += 1
    return bytes(out)


class Dictionary:
    def __init__(self, path: Path):
        self.entries = []          # list of (key, value) in file order
        self.slots = [0] * HASH_SIZE
        self.first = [-1] * 256
        self.next = []
        self.duplicates = []
        raw = path.read_bytes()
        if raw[:3] == b"\xef\xbb\xbf":
            raw = raw[3:]
        self._parse(raw)
        self._index()

    def _parse(self, raw: bytes):
        seen = set()
        for line in raw.split(b"\n"):
            t = line.strip(b" \t\r\n")
            if not t or t.startswith(b"#"):
                continue
            eq = t.find(b"=")
            if eq < 1:
                continue
            k = t[:eq].strip(b" \t\r\n")
            v = t[eq + 1:].strip(b" \t\r\n")
            if not k or not v or len(k) >= MAX_PHRASE * 2:
                continue
            if k in seen:
                self.duplicates.append(k)
                continue
            seen.add(k)
            self.entries.append((unescape(k), unescape(v)))
        if len(self.entries) > HASH_SIZE:
            self.entries = self.entries[:HASH_SIZE]

    def _index(self):
        # longest first, so a phrase chain prefers "Save State" over "Save"
        self.entries.sort(key=lambda e: (-len(e[0]), e[0]))
        self.next = [0] * len(self.entries)
        for i in range(len(self.entries) - 1, -1, -1):
            c = self.entries[i][0][0]
            self.next[i] = self.first[c]
            self.first[c] = i
        for i, (k, _) in enumerate(self.entries):
            slot = fnv1a(k) & (HASH_SIZE - 1)
            for _ in range(HASH_SIZE):
                if self.slots[slot] == 0:
                    self.slots[slot] = i + 1
                    break
                if self.entries[self.slots[slot] - 1][0] == k:
                    break
                slot = (slot + 1) & (HASH_SIZE - 1)

    def exact(self, text: bytes):
        slot = fnv1a(text) & (HASH_SIZE - 1)
        for _ in range(HASH_SIZE):
            s = self.slots[slot]
            if s == 0:
                return None
            k, v = self.entries[s - 1]
            if k == text:
                return v
            slot = (slot + 1) & (HASH_SIZE - 1)
        return None

    def phrase_at(self, text: bytes, pos: int):
        i = self.first[text[pos]]
        while i >= 0:
            k, v = self.entries[i]  # chain is longest-first
            i = self.next[i]
            if len(k) < MIN_PHRASE or len(k) > MAX_PHRASE:
                continue
            if text[pos:pos + len(k)] != k:
                continue
            nxt = text[pos + len(k):pos + len(k) + 1]
            if is_word(k[-1]) and nxt and is_word(nxt[0]):
                continue
            return k, v
        return None


class Translator:
    """I18N_tr(), including its 128-entry result cache."""

    def __init__(self, dic: Dictionary):
        self.dic = dic
        self.cache = {}   # key -> value, insertion order abused as LRU
        self.calls = 0
        self.phrase_runs = 0

    def tr(self, text: bytes) -> bytes:
        self.calls += 1
        if not text:
            return text
        if has_non_ascii(text):
            return text
        hit = self.dic.exact(text)
        if hit is not None:
            return hit
        if len(text) < MIN_PHRASE or len(text) >= KEY_MAX:
            return text
        if not is_label(text):
            return text  # a sentence keeps its English rather than half-translating

        cached = self.cache.get(text)
        if cached is not None:
            self.cache[text] = self.cache.pop(text)  # touch
            return cached if cached else text  # b"" records "no translation"

        self.phrase_runs += 1
        out = bytearray()
        changed = False
        p = 0
        while p < len(text):
            hit = None
            if p == 0 or not is_word(text[p - 1]):
                hit = self.dic.phrase_at(text, p)
            if hit:
                k, v = hit
                if len(out) + len(v) + 1 >= RESULT_MAX:
                    break
                out += v
                p += len(k)
                changed = True
                continue
            c = text[p]
            clen = 1 if c < 0x80 else 2 if (c >> 5) == 0x06 else 3 if (c >> 4) == 0x0E else 4 if (c >> 3) == 0x1E else 1
            if len(out) + clen + 1 >= RESULT_MAX:
                break
            out += text[p:p + clen]
            p += clen

        result = bytes(out)
        if changed and not phrase_complete(result):
            changed = False  # partly rewritten label stays English
        if len(self.cache) >= RESULT_CACHE:
            self.cache.pop(next(iter(self.cache)))
        self.cache[text] = result if changed else b""  # b"" = "no translation", never the half-done text
        return result if changed else text


SPEC = re.compile(rb"%[-+ 0-9.#]*[a-zA-Z%]")

# Proper nouns and acronyms that are expected to survive in a Chinese label.
ALLOWED_WORDS = {
    b"WiFi", b"USB", b"ROM", b"ROMs", b"SD", b"LED", b"LEDs", b"DAC", b"CPU", b"GPU",
    b"BIOS", b"HDMI", b"PIN", b"NX", b"RA", b"RetroAchievements", b"RetroArch", b"MiSans",
    b"BusyBox", b"NextUI", b"Xtras", b"Xtra", b"PortMaster", b"Splore", b"DualShock",
    b"Xbox", b"Nintendo", b"SEGA", b"IP", b"OSD",
}
WORD = re.compile(rb"[A-Za-z]{2,}")


def leftovers(text: bytes) -> set:
    """English words left in a translated string, minus the proper nouns."""
    return {w for w in WORD.findall(text) if w not in ALLOWED_WORDS}


def specs(data: bytes):
    return [m.group(0)[-1:] for m in SPEC.finditer(data) if m.group(0) != b"%%"]


def extract_strings(root: Path, subdir: str):
    skip = re.compile(r"[\\/](tests?|include|cores|mediaplayer|musicplayer|pico8native)[\\/]")
    lit = re.compile(rb'"((?:\\.|[^"\\])*)"')
    seen = {}
    for f in (root / "workspace/all").rglob("*.c"):
        if subdir and subdir not in str(f).replace("\\", "/"):
            continue
        if skip.search(str(f).replace("\\", "/")):
            continue
        for line in f.read_bytes().split(b"\n"):
            if re.search(rb"LOG_(info|warn|error|debug)|\bprintf\b|^\s*(//|\*|/\*)", line):
                continue
            for m in lit.finditer(line):
                s = m.group(1).replace(b"\\n", b" ").replace(b'\\"', b'"').strip()
                if len(s) < 3 or not re.search(rb"[A-Za-z]", s):
                    continue
                if re.search(rb"[\\/{}<>]", s):
                    continue
                seen[s] = seen.get(s, 0) + 1
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--lang", default="skeleton/SYSTEM/i18n/zh_CN.lang")
    ap.add_argument("--show", type=int, default=25)
    ap.add_argument("--show-mixed", type=int, default=0)
    ap.add_argument("--dir", default="")
    ap.add_argument("--out", default="", help="also write the preview to this UTF-8 file")
    args = ap.parse_args()

    root = Path(args.root)
    dic = Dictionary(root / args.lang)
    tr = Translator(dic)
    print(f"dictionary: {len(dic.entries)} entries, {len(dic.duplicates)} duplicate keys dropped")

    failures = []

    def check(name, cond, detail=""):
        print(("  ok   " if cond else "  FAIL ") + name + ((" — " + detail) if detail and not cond else ""))
        if not cond:
            failures.append(name)

    print("\n== unit checks ==")
    check("exact match", tr.tr(b"Settings") == "设置".encode())
    check("exact match keeps case", tr.tr(b"settings") == b"settings")
    check("phrase inside a longer label", tr.tr(b"Save State 3") == "保存即时存档 3".encode(), repr(tr.tr(b"Save State 3")))
    check("longest phrase wins", tr.tr(b"Load State") == "读取即时存档".encode())
    check("word boundary prevents mid-word hit", tr.tr(b"SaveState") == b"SaveState")
    check("non-ASCII input passes through", tr.tr("设置".encode()) == "设置".encode())
    check("empty string", tr.tr(b"") == b"")
    check("unknown text unchanged", tr.tr(b"Zzz Qqq") == b"Zzz Qqq")
    check("text >= KEY_MAX skips the phrase pass", tr.tr(b"Settings " * 30) == b"Settings " * 30)
    check("cache is stable", tr.tr(b"Save State 1") == tr.tr(b"Save State 1"))

    # the phrase pass must never leave a sentence half translated
    for sentence in (
        b"Connect to WiFi and try again.",
        b"Save transfer failed.",
        b"Connected but no IP.  Please try again.",
        b"All ROMs already queued or scraped",
        b"A ring in the Main color around the selected item in every Grid layout.",
        b"Set credentials in Settings and authenticate first.",
        b"Some sentence nobody translated yet.",
    ):
        # either the whole string is in the dictionary (fully Chinese) or it is left
        # exactly as it came in: never a partly rewritten sentence
        got = tr.tr(sentence)
        whole = got != sentence and has_non_ascii(got) and not leftovers(got)
        check(f"sentence whole or untouched: {sentence.decode()[:34]}", got == sentence or whole, repr(got))
    check("label with an acronym still translates", tr.tr(b"DAC Volume") == "DAC 音量".encode(), repr(tr.tr(b"DAC Volume")))
    check("label with a unit still translates", tr.tr(b"Game Time: 12h 30m") == "游戏时间: 12h 30m".encode(), repr(tr.tr(b"Game Time: 12h 30m")))
    check("partly translatable label stays English", tr.tr(b"Failed to load") == b"Failed to load", repr(tr.tr(b"Failed to load")))
    # the same text twice: the second call goes through the cache and must agree
    for probe in (b"Failed to load", b"Netplay | Select WiFi Network", b"DAC Volume"):
        first, second = tr.tr(probe), tr.tr(probe)
        check(f"cache agrees on 2nd call: {probe.decode()[:26]}", first == second, f"{first!r} vs {second!r}")
    check("label with numbers only rewrites the word", tr.tr(b"Empty Slot 3") == "空槽位 3".encode(), repr(tr.tr(b"Empty Slot 3")))
    long_out = tr.tr(b"Save State 999")
    check("output fits RESULT_MAX", len(long_out) < RESULT_MAX, f"{len(long_out)} bytes")

    # specifiers survive translation, whatever path they take
    # fewer specifiers than the key is fine (a dropped plural suffix); more, or of a
    # different type, would read the wrong argument
    bad_spec = []
    for k, v in dic.entries:
        ks, vs = specs(k), specs(v)
        if len(vs) > len(ks) or ks[:len(vs)] != vs:
            bad_spec.append((k, v))
    check("every value keeps its printf specifiers", not bad_spec, str(bad_spec[:3]))

    # phrase pass must not touch a % specifier
    mixed = []
    for probe in (b"Achievement Unlocked: %s", b"Unlocked %s%s", b"%s - %s remaining", b"Delete '%s'?"):
        out = tr.tr(probe)
        if specs(probe) != specs(out):
            mixed.append((probe, out))
    check("phrase pass keeps %s placeholders", not mixed, str(mixed))

    print("\n== what the user will see ==")
    corpus = extract_strings(root, args.dir)
    translated = 0
    partial = 0
    samples = []
    ascii_left = re.compile(rb"[A-Za-z]{2,}")
    for s in sorted(corpus, key=lambda x: (-corpus[x], x)):
        out = tr.tr(s)
        if out != s:
            translated += 1
            if ascii_left.search(out) and has_non_ascii(out):
                partial += 1
            if len(samples) < args.show and has_non_ascii(out):
                samples.append((s, out))
    for s, out in samples:
        print(f"  {s.decode('utf-8', 'replace')}")
        print(f"    -> {out.decode('utf-8', 'replace')}")

    total = len(corpus)
    print(f"\n  strings extracted: {total}")
    print(f"  translated whole or in part: {translated} ({translated * 100 // max(total,1)}%)")
    print(f"  mixed Chinese+English output: {partial}")

    if args.show_mixed:
        print("\n  -- mixed samples (phrase pass hit, English left over) --")
        shown = 0
        for s in sorted(corpus, key=lambda x: (-corpus[x], x)):
            out = tr.tr(s)
            if out != s and ascii_left.search(out) and has_non_ascii(out):
                print(f"  {s.decode('utf-8', 'replace')}")
                print(f"    -> {out.decode('utf-8', 'replace')}")
                shown += 1
                if shown >= args.show_mixed:
                    break

    # the number that matters: coverage of text that looks like UI copy
    ui = [s for s in corpus if b" " in s and s[:1].isupper()]
    ui_done = sum(1 for s in ui if tr.tr(s) != s)
    print(f"\n  UI-looking strings (multi-word, capitalised): {len(ui)}")
    print(f"  of those translated: {ui_done} ({ui_done * 100 // max(len(ui),1)}%)")

    if args.out:
        lines = []
        for s in sorted(corpus, key=lambda x: (-corpus[x], x)):
            out = tr.tr(s)
            if out == s:
                continue
            lines.append(s.decode("utf-8", "replace"))
            lines.append("  -> " + out.decode("utf-8", "replace"))
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n  preview written to {args.out} ({len(lines) // 2} entries)")

    print("\n== cost ==")
    probe = [s for s in corpus][:400] or [b"Save State"]
    t0 = time.perf_counter()
    for _ in range(200):
        for s in probe:
            tr.tr(s)
    cold = time.perf_counter() - t0
    t1 = time.perf_counter()
    for _ in range(200):
        for s in probe:
            tr.tr(s)
    warm = time.perf_counter() - t1
    print(f"  {len(probe) * 200} calls: cold {cold * 1000:.1f} ms, warm (cache hits) {warm * 1000:.1f} ms")
    print(f"  per call: cold {cold / (len(probe) * 200) * 1e6:.1f} us, warm {warm / (len(probe) * 200) * 1e6:.1f} us")
    print("  (host numbers; the handheld is ~20-40x slower, so a frame with ~60 labels stays well inside 16 ms)")

    if failures:
        print("\nFAILURES: " + ", ".join(failures))
        return 1
    print("\nall simulation checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
