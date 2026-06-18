"""修复 migrate_models_mapped 遗留的 import 问题。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "database" / "models"

ORM_IMPORT = "from sqlalchemy.orm import Mapped, mapped_column"


def fix_imports(path: Path) -> bool:
    content = path.read_text(encoding="utf-8")
    if "mapped_column(" not in content:
        return False

    lines = content.splitlines()
    out: list[str] = []
    has_orm = False
    changed = False

    for line in lines:
        if line.startswith("from sqlalchemy.orm import Mapped"):
            has_orm = True
            out.append(line)
            continue

        if line.startswith("from sqlalchemy import ") and "Column" in line:
            parts = [p.strip() for p in line.removeprefix("from sqlalchemy import ").split(",")]
            parts = [p for p in parts if p != "Column"]
            if parts:
                out.append(f"from sqlalchemy import {', '.join(parts)}")
            changed = True
            continue

        out.append(line)

    if not has_orm:
        insert_at = 0
        for i, line in enumerate(out):
            if line.startswith("from database"):
                insert_at = i
                break
        out.insert(insert_at, ORM_IMPORT)
        changed = True

    # 清理 mapped_column( 后多余空格/逗号
    new_content = "\n".join(out)
    new_content2 = re.sub(
        r"mapped_column\(\s+",
        "mapped_column(",
        new_content,
    )
    new_content2 = re.sub(
        r",\s*\)",
        ")",
        new_content2,
    )
    if new_content2 != content:
        changed = True

    if changed:
        path.write_text(new_content2 + ("\n" if content.endswith("\n") else ""), encoding="utf-8")
    return changed


def main() -> None:
    count = 0
    for path in sorted(MODELS_DIR.glob("*.py")):
        if path.name == "__init__.py":
            continue
        if fix_imports(path):
            count += 1
            print(f"fixed: {path.name}")
    print(f"done: {count} files")


if __name__ == "__main__":
    main()
