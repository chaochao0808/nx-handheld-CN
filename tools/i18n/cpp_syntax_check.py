#!/usr/bin/env python3
"""Report C++ syntax errors (tree-sitter) — for show2, which has no C toolchain here.

    python -m pip install tree_sitter tree_sitter_cpp
    python tools/i18n/cpp_syntax_check.py workspace/all/show2/show2.cpp

Says "N nodes of concern" and points at them. X-macro and member-initializer heavy
files can report a few false positives; what matters is that none land on the lines
you touched.
"""

import sys
from pathlib import Path

import tree_sitter_cpp
from tree_sitter import Language, Parser


def main() -> int:
    files = sys.argv[1:] or ["workspace/all/show2/show2.cpp"]
    parser = Parser(Language(tree_sitter_cpp.language()))
    rc = 0
    for name in files:
        src = Path(name).read_bytes()
        lines = src.decode("utf-8", "replace").splitlines()
        tree = parser.parse(src)
        bad = []

        def walk(node):
            if node.type == "ERROR" or node.is_missing:
                bad.append(node)
            for child in node.children:
                walk(child)

        walk(tree.root_node)
        print(f"{name}: {len(bad)} syntax node(s) of concern")
        for node in bad[:12]:
            row, col = node.start_point
            text = lines[row][col:col + 70] if row < len(lines) else ""
            kind = "MISSING " + node.type if node.is_missing else "ERROR"
            print(f"  line {row + 1}: {kind}: {text!r}")
        if bad:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
