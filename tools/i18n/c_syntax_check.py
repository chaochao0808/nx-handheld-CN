#!/usr/bin/env python3
"""Report C syntax errors in any file, without a compiler.

    python -m pip install tree_sitter tree_sitter_c
    python tools/i18n/c_syntax_check.py workspace/all/common/config.c ...

tree-sitter parses the text as-is (it does not run the preprocessor), so a file that
leans on X-macros reports a few false positives at the macro call sites. What
matters is that nothing lands on the lines you touched.
"""

import sys
from pathlib import Path

import tree_sitter_c
from tree_sitter import Language, Parser


def main() -> int:
    files = sys.argv[1:]
    if not files:
        print(__doc__)
        return 2
    parser = Parser(Language(tree_sitter_c.language()))
    worst = 0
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
        worst = max(worst, len(bad))
    return 0 if worst == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
