"""检索 data/cde 目录下序号或登记号重复的 CDE 文件并打印。

文件名格式：{总条数}-{序号}-{登记号}.html
- 序号重复：同一（总条数, 序号）对应多个文件（登记号不同）
- 登记号重复：同一登记号对应多个文件

用法（在项目根目录）:
  python -m tests.cde.erratum.find_duplicate_files
  python -m tests.cde.erratum.find_duplicate_files "D:/other/cde"
"""

import re
import sys
from pathlib import Path

# 带「总条数-序号-登记号」的文件名
FILENAME_PATTERN = re.compile(r"^(\d+)-(\d+)-(.+)\.html$", re.IGNORECASE)


def collect_files(root_dir: Path):
    """递归收集 root_dir 下所有匹配的 .html 文件，解析为 (总条数, 序号, 登记号, 相对路径)。"""
    root_dir = root_dir.resolve()
    if not root_dir.is_dir():
        return []
    results = []
    for path in root_dir.rglob("*.html"):
        if not path.is_file():
            continue
        m = FILENAME_PATTERN.match(path.name)
        if not m:
            continue
        total = int(m.group(1))
        serial = int(m.group(2))
        registration = m.group(3).strip()
        try:
            rel = path.relative_to(root_dir)
        except ValueError:
            rel = path
        results.append((total, serial, registration, str(rel)))
    return results


def main(root: str | Path | None = None) -> None:
    if root is None:
        # 默认：项目根目录下的 data/cde
        root = Path(__file__).resolve().parents[3] / "data" / "cde"
    else:
        root = Path(root)
    if not root.exists():
        print(f"目录不存在: {root}")
        return
    rows = collect_files(root)
    if not rows:
        print(f"未在 {root} 下找到匹配「总条数-序号-登记号.html」的文件")
        return

    # 按 (总条数, 序号) 分组 → 序号重复
    by_key: dict[tuple[int, int], list[str]] = {}
    for total, serial, registration, rel in rows:
        key = (total, serial)
        by_key.setdefault(key, []).append(rel)
    # 按 登记号 分组 → 登记号重复
    by_reg: dict[str, list[str]] = {}
    for total, serial, registration, rel in rows:
        by_reg.setdefault(registration, []).append(rel)

    print(f"扫描目录: {root}")
    print(f"匹配文件数: {len(rows)}")
    print("-" * 60)

    # 打印序号重复（同一总条数下同一序号对应多个文件）
    serial_dups = [(k, v) for k, v in by_key.items() if len(v) > 1]
    if serial_dups:
        print("【序号重复】同一（总条数, 序号）对应多个文件：")
        for (total, serial), paths in sorted(serial_dups):
            print(f"  总条数={total}, 序号={serial} ({len(paths)} 个文件):")
            for p in sorted(paths):
                print(f"    {p}")
        print()
    else:
        print("【序号重复】无")
        print()

    # 打印登记号重复
    reg_dups = [(reg, paths) for reg, paths in by_reg.items() if len(paths) > 1]
    if reg_dups:
        print("【登记号重复】同一登记号对应多个文件：")
        for registration, paths in sorted(reg_dups):
            print(f"  登记号={registration} ({len(paths)} 个文件):")
            for p in sorted(paths):
                print(f"    {p}")
        print()
    else:
        print("【登记号重复】无")

    if not serial_dups and not reg_dups:
        print("未发现重复。")


if __name__ == "__main__":
    root_arg = sys.argv[1] if len(sys.argv) > 1 else None
    main(root_arg)
