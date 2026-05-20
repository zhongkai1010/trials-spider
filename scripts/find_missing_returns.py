#!/usr/bin/env python3
"""Scan for functions/methods missing return type annotations."""

import ast
import sys
from pathlib import Path


def scan_file(path: Path):
    try:
        src = path.read_text(encoding="utf-8")
    except Exception as e:
        print(f"ERROR reading {path}: {e}", file=sys.stderr)
        return []
    try:
        tree = ast.parse(src)
    except Exception as e:
        print(f"ERROR parsing {path}: {e}", file=sys.stderr)
        return []

    results = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if node.name == "__init__":
                continue
            if node.returns is None:
                results.append((path, node.name, node.lineno))
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    if item.name == "__init__":
                        continue
                    if item.returns is None:
                        results.append((path, f"{node.name}.{item.name}", item.lineno))
    return results


def main():
    root = Path("databse/repositories")
    all_missing = []
    for py in sorted(root.rglob("*.py")):
        all_missing.extend(scan_file(py))
    if not all_missing:
        print("All functions have return type annotations.")
        return 0
    for p, name, lineno in all_missing:
        print(f"{p.name} — {name} @ L{lineno}")
    print(f"\nTotal: {len(all_missing)} missing")
    return 0


if __name__ == "__main__":
    sys.exit(main())
