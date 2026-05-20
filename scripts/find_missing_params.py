#!/usr/bin/env python3
"""Scan for functions/methods missing parameter type annotations."""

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
            _check_function(node, path, results)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    _check_function(item, path, results, class_name=node.name)
    return results


def _check_function(node, path, results, class_name=None):
    prefix = f"{class_name}." if class_name else ""
    for arg in node.args.args:
        if arg.arg in ("self", "cls"):
            continue
        if arg.annotation is None:
            results.append((path, f"{prefix}{node.name}", arg.arg, node.lineno))
    # *args, **kwargs
    if node.args.vararg and node.args.vararg.arg not in ("self", "cls"):
        if node.args.vararg.annotation is None:
            results.append((path, f"{prefix}{node.name}", f"*{node.args.vararg.arg}", node.lineno))
    if node.args.kwarg and node.args.kwarg.arg not in ("self", "cls"):
        if node.args.kwarg.annotation is None:
            results.append((path, f"{prefix}{node.name}", f"**{node.args.kwarg.arg}", node.lineno))
    # keyword-only args
    for arg in node.args.kwonlyargs:
        if arg.annotation is None:
            results.append((path, f"{prefix}{node.name}", arg.arg, node.lineno))


def main():
    root = Path("databse/repositories")
    all_missing = []
    for py in sorted(root.rglob("*.py")):
        all_missing.extend(scan_file(py))
    if not all_missing:
        print("All parameters have type annotations.")
        return 0
    for p, func, param, lineno in all_missing:
        print(f"{p.name} — {func} — param '{param}' @ L{lineno}")
    print(f"\nTotal: {len(all_missing)} missing parameter annotations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
