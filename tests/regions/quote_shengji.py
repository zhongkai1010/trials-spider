"""将 province.json 中每条记录的 shengji 用 GBK 编码后 URL 引用并打印.

读取 tests/regions/province.json，对每项的 shengji 执行 urllib.parse.quote(text, encoding='gbk') 并打印结果。
"""

import json
import sys
from pathlib import Path
from urllib.parse import quote


def main() -> None:
    """加载 province.json，逐条打印 shengji 的 quote(text, encoding='gbk') 结果."""
    script_dir = Path(__file__).resolve().parent
    json_path = script_dir / "province.json"

    if not json_path.exists():
        print(f"文件不存在: {json_path}", file=sys.stderr)
        sys.exit(1)

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        print("JSON 根节点不是数组", file=sys.stderr)
        sys.exit(1)

    print("=" * 60)
    print("shengji -> quote(shengji, encoding='gbk')")
    print("=" * 60)

    for i, item in enumerate(data, 1):
        if not isinstance(item, dict):
            print(f"  [{i}] 非对象: {item!r}")
            continue
        shengji = item.get("shengji", "")
        if not shengji:
            quoted = ""
        else:
            quoted = quote(shengji, encoding="gbk")
        print(f"  [{i}] {shengji!r} -> {quoted!r}")


if __name__ == "__main__":
    main()
