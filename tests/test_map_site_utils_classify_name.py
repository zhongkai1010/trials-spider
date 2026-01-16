# 添加项目根目录到 Python 路径（与现有 tests 保持一致）
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from apps.map_site.utils.utils import classify_name  # noqa: E402


def main() -> None:
    samples = [
        "中国人民解放军联勤保障部队第九00医院",
        "中国人民解放军联勤保障部队第九六0医院",
        "中国人民解放军第三0二医院",
        "中国人民解放军第三0七医院",
        "中国人民解放军联勤保障部队第九四0医院",
        "中国人民解放军联勤保障部队第九二0医院",
        "联勤保障部队第九00医院",
        "绵阳四0四医院",
        "三二0一医院",
        "联勤保障部队第九四0医院",
        "中国人民解放军联勤保障部队第九八0医院",
    ]

    for name in samples:
        print(f"名称：{name}，类型：{classify_name(name)}")


if __name__ == "__main__":
    main()
