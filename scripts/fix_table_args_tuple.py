"""修复 __table_args__ 单元素元组缺少尾逗号。"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "database" / "models"


def fix_source(source: str) -> str:
    tree = ast.parse(source)
    lines = source.splitlines()
    changed = False

    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        for stmt in node.body:
            if not isinstance(stmt, ast.Assign):
                continue
            if not any(isinstance(t, ast.Name) and t.id == "__table_args__" for t in stmt.targets):
                continue

            expr = ast.get_source_segment(source, stmt.value)
            if not expr:
                continue

            try:
                parsed = ast.parse(expr, mode="eval").body
            except SyntaxError:
                continue

            if not (
                isinstance(parsed, ast.Call)
                and isinstance(parsed.func, ast.Name)
                and parsed.func.id == "Index"
            ):
                continue

            if expr.rstrip().endswith(",)"):
                continue

            fixed_expr = expr.rstrip()[:-1] + ",)"
            start = stmt.value.lineno - 1
            end = stmt.value.end_lineno
            new_block = fixed_expr.splitlines()
            lines[start:end] = new_block
            changed = True

    if not changed:
        return source
    return "\n".join(lines) + ("\n" if source.endswith("\n") else "")


def main() -> None:
    count = 0
    for path in sorted(MODELS_DIR.glob("*.py")):
        if path.name == "__init__.py":
            continue
        original = path.read_text(encoding="utf-8")
        fixed = fix_source(original)
        if fixed != original:
            path.write_text(fixed, encoding="utf-8")
            count += 1
            print(f"fixed: {path.name}")
    print(f"done: {count} files")


if __name__ == "__main__":
    main()
