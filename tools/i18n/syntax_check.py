#!/usr/bin/env python3
"""Parse the localization block out of api.c and report C syntax errors.

For dev boxes that have no C toolchain (the normal case on Windows): tree-sitter
parses the exact text that ships, so a stray brace or a missing semicolon in the
dictionary code shows up here instead of in a cross-compile an hour later.

    python -m pip install tree_sitter tree_sitter_c
    python tools/i18n/syntax_check.py

Only the self-contained block is checked (it needs nothing but libc); the call
sites it hooks into are one-identifier edits covered by api.h's declarations.
"""

import sys
from pathlib import Path

import tree_sitter_c
from tree_sitter import Language, Parser

BEGIN = "// ---- Localization (i18n)"
END = "// Render UTF-8 to a NEW surface"

PREAMBLE = """#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SDCARD_PATH "/tmp/sd"
#define LOG_info(...) ((void)0)
"""

EPILOGUE = """
int main(void) {
	puts(I18N_tr("Settings"));
	return 0;
}
"""


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    api = (root / "workspace/all/common/api.c").read_text(encoding="utf-8", errors="replace")

    start = api.find(BEGIN)
    end = api.find(END, start)
    if start < 0 or end < 0:
        print("could not locate the i18n block in api.c")
        return 2

    block = api[start:end]
    source = PREAMBLE + block + EPILOGUE
    print(f"i18n block: {block.count(chr(10))} lines")

    parser = Parser(Language(tree_sitter_c.language()))
    tree = parser.parse(source.encode())

    problems = []

    def walk(node):
        if node.type == "ERROR" or node.is_missing:
            problems.append(node)
        for child in node.children:
            walk(child)

    walk(tree.root_node)

    for node in problems:
        row, col = node.start_point
        text = source.splitlines()[row][col:col + 70] if row < len(source.splitlines()) else ""
        kind = "MISSING " + node.type if node.is_missing else "ERROR"
        print(f"  line {row + 1}: {kind}: {text!r}")

    if not problems:
        print("no syntax errors")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
