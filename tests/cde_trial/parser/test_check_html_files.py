"""测试 CDE HTML 内容完整性校验函数

校验同目录下的所有 HTML 文件，打印校验结果。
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


def test_check_html_files():
    """测试校验同目录下的所有 HTML 文件"""
    # 获取当前目录
    current_dir = Path(__file__).parent

    print("=" * 80)
    print("测试 CDE HTML 内容完整性校验函数")
    print("=" * 80)
    print(f"测试目录: {current_dir}")
    print("-" * 80)

    # 获取所有 HTML 文件
    html_files = sorted(current_dir.glob("*.html"))

    if not html_files:
        print("  未找到 HTML 文件")
        return

    print(f"  找到 {len(html_files)} 个 HTML 文件")
    print("-" * 80)

    # 统计信息
    total_files = 0
    complete_files = 0
    incomplete_files = 0
    error_files = 0

    # 遍历每个文件进行校验
    for idx, html_file in enumerate(html_files, 1):
        total_files += 1
        print(f"\n文件 {idx}/{len(html_files)}: {html_file.name}")
        print("-" * 80)

        # 读取文件
        try:
            html_content = get_file_content(str(html_file), encoding="utf-8")
            print(f"  文件读取成功，内容长度: {len(html_content)} 字符")
        except Exception as e:
            error_files += 1
            print(f"  错误: 无法读取文件: {e}")
            print("-" * 80)
            continue

        # 校验完整性
        try:
            completeness = check_html_completeness(html_content)
            is_complete = is_html_complete(html_content)
            missing_sections = get_missing_sections(html_content)

            print(f"  是否完整: {'✓ 是' if is_complete else '✗ 否'}")
            print()

            # 打印各部分检查结果
            print("  各部分检查结果:")
            for section_name, exists in completeness.items():
                status = "✓ 存在" if exists else "✗ 缺失"
                print(f"    {section_name}: {status}")

            print()

            # 打印缺失的部分
            if missing_sections:
                incomplete_files += 1
                print(f"  缺失的部分 ({len(missing_sections)} 个):")
                for section in missing_sections:
                    print(f"    - {section}")
            else:
                complete_files += 1
                print("  所有必需部分都存在")

        except Exception as e:
            error_files += 1
            print(f"  错误: 校验失败: {e}")
            import traceback

            traceback.print_exc()

        print("-" * 80)

    # 打印汇总信息
    print("\n" + "=" * 80)
    print("校验结果汇总")
    print("=" * 80)
    print(f"  总文件数: {total_files}")
    print(f"  完整文件数: {complete_files}")
    print(f"  不完整文件数: {incomplete_files}")
    print(f"  错误文件数: {error_files}")
    print("=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    test_check_html_files()
