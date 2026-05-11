"""测试 CDE HTML 内容完整性校验函数

测试校验函数是否正确检查 HTML 内容是否包含完整的信息部分。
"""

import sys
from pathlib import Path

# 添加项目根目录到路径，以便导入模块
project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from apps.cde_trial.utils.check import (  # noqa: E402, I001
    check_html_completeness,
    get_missing_sections,
    is_html_complete,
)
from common.file import get_file_content


def test_check_ctr20180892():
    """测试校验 CTR20180892 HTML 文件"""
    # 固定文件路径
    html_file_path = Path(r"D:\药物临床试验登记与信息公示平台\20260123\CTR20180892.html")

    print("=" * 80)
    print("测试 CDE HTML 内容完整性校验函数")
    print("=" * 80)
    print(f"文件路径: {html_file_path}")
    print("-" * 80)

    # 检查文件是否存在
    if not html_file_path.exists():
        print(f"错误: 文件不存在: {html_file_path}")
        return

    # 读取 HTML 文件
    print("步骤1: 读取 HTML 文件...")
    try:
        html_content = get_file_content(str(html_file_path), encoding="utf-8")
        print(f"  文件读取成功，内容长度: {len(html_content)} 字符")
    except Exception as e:
        print(f"  错误: 无法读取文件: {e}")
        return

    print("-" * 80)

    # 校验完整性
    print("步骤2: 校验 HTML 内容完整性...")
    completeness = check_html_completeness(html_content)
    is_complete = is_html_complete(html_content)
    missing_sections = get_missing_sections(html_content)

    print(f"  是否完整: {is_complete}")
    print("-" * 80)

    # 打印各部分检查结果
    print("步骤3: 各部分检查结果...")
    for section_name, exists in completeness.items():
        status = "✓ 存在" if exists else "✗ 缺失"
        print(f"  {section_name}: {status}")

    print("-" * 80)

    # 打印缺失的部分
    if missing_sections:
        print("步骤4: 缺失的部分...")
        for section in missing_sections:
            print(f"  - {section}")
    else:
        print("步骤4: 所有必需部分都存在")

    print("=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    test_check_ctr20180892()
