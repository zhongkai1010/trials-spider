"""一次性脚本：将 database/models 下 Column 写法迁移为 Mapped + mapped_column。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "database" / "models"

TYPE_MAP = {
    "Integer": "int",
    "String": "str",
    "Text": "str",
    "Float": "float",
}

FIELD_RE = re.compile(r"^(\s*)(\w+)\s*=\s*Column\((.*)\)\s*$")
MULTILINE_START_RE = re.compile(r"^(\s*)(\w+)\s*=\s*Column\(\s*$")


def _first_col_type(args: str) -> str:
    args = args.strip()
    if not args:
        return "Any"
    head = args.split(",", 1)[0].strip()
    m = re.match(r"(\w+)(?:\([^)]*\))?", head)
    return m.group(1) if m else "Any"


def _mapped_annotation(col_type: str, args: str) -> str:
    py_type = TYPE_MAP.get(col_type, "Any")
    if "primary_key=True" in args or "nullable=False" in args:
        return f"Mapped[{py_type}]"
    return f"Mapped[{py_type} | None]"


def _convert_column_line(indent: str, name: str, args: str) -> str:
    col_type = _first_col_type(args)
    ann = _mapped_annotation(col_type, args)
    return f"{indent}{name}: {ann} = mapped_column({args})"


def _update_imports(content: str) -> str:
    if "mapped_column" in content:
        return content

    lines = content.splitlines()
    out: list[str] = []
    sqlalchemy_import_idx: int | None = None

    for i, line in enumerate(lines):
        if line.startswith("from sqlalchemy import ") and "Column" in line:
            sqlalchemy_import_idx = i
            imports = line.removeprefix("from sqlalchemy import ").strip()
            parts = [p.strip() for p in imports.split(",")]
            parts = [p for p in parts if p != "Column"]
            if parts:
                out.append(f"from sqlalchemy import {', '.join(parts)}")
            else:
                sqlalchemy_import_idx = None
            continue
        out.append(line)

    if sqlalchemy_import_idx is not None:
        insert_at = sqlalchemy_import_idx + 1
        # 插在 sqlalchemy import 后、database import 前
        for j, line in enumerate(out):
            if line.startswith("from database"):
                insert_at = j
                break
        out.insert(insert_at, "from sqlalchemy.orm import Mapped, mapped_column")
    else:
        # 无 sqlalchemy import（不应出现）
        for j, line in enumerate(out):
            if line.startswith("from database"):
                out.insert(j, "from sqlalchemy.orm import Mapped, mapped_column")
                break

    return "\n".join(out) + ("\n" if content.endswith("\n") else "")


def migrate_file(path: Path) -> bool:
    original = path.read_text(encoding="utf-8")
    if "Column(" not in original:
        return False

    lines = original.splitlines()
    out: list[str] = []
    i = 0
    changed = False

    while i < len(lines):
        line = lines[i]
        m = FIELD_RE.match(line)
        if m:
            out.append(_convert_column_line(m.group(1), m.group(2), m.group(3)))
            changed = True
            i += 1
            continue

        m2 = MULTILINE_START_RE.match(line)
        if m2:
            indent, name = m2.group(1), m2.group(2)
            buf = [line.split("=", 1)[1].strip()]  # "Column("
            i += 1
            while i < len(lines):
                buf.append(lines[i].strip())
                if lines[i].strip().endswith(")"):
                    break
                i += 1
            args = " ".join(buf)
            args = args.removeprefix("Column(")
            if args.endswith(")"):
                args = args[:-1]
            out.append(_convert_column_line(indent, name, args))
            changed = True
            i += 1
            continue

        out.append(line)
        i += 1

    if not changed:
        return False

    new_content = _update_imports("\n".join(out) + ("\n" if original.endswith("\n") else ""))
    path.write_text(new_content, encoding="utf-8")
    return True


def main() -> None:
    count = 0
    for path in sorted(MODELS_DIR.glob("*.py")):
        if path.name == "__init__.py":
            continue
        if migrate_file(path):
            count += 1
            print(f"migrated: {path.name}")
    print(f"done: {count} files")


if __name__ == "__main__":
    main()
