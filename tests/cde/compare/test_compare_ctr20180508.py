"""测试 CDE 数据比较函数

固定比较两个文件，验证比较函数是否正确。
"""

import sys
from pathlib import Path

# 添加项目根目录到路径，以便导入模块
project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from apps.cde.utils.compare import (  # noqa: E402, I001
    COMPARE_FIELDS,
    build_change_log_row,
    has_diff,
    normalize_value,
    parse_dir_html,
)


def test_compare_ctr20180508():
    """测试比较 CTR20180508 的两个版本文件"""
    # 固定文件路径
    old_file_path = Path(r"D:\药物临床试验登记与信息公示平台\20260121\CTR20180508.html")
    new_file_path = Path(r"D:\药物临床试验登记与信息公示平台\20260123\CTR20180508.html")
    registration_number = "CTR20180508"
    source_time = "20260121"
    compare_time = "20260123"

    print("=" * 80)
    print("测试 CDE 数据比较函数")
    print("=" * 80)
    print(f"注册号: {registration_number}")
    print(f"源文件: {old_file_path}")
    print(f"比较文件: {new_file_path}")
    print("-" * 80)

    # 检查文件是否存在
    if not old_file_path.exists():
        print(f"错误: 源文件不存在: {old_file_path}")
        return
    if not new_file_path.exists():
        print(f"错误: 比较文件不存在: {new_file_path}")
        return

    # 解析文件
    print("步骤1: 解析文件...")
    old_dir = old_file_path.parent
    new_dir = new_file_path.parent

    old_data = parse_dir_html(old_dir, registration_number)
    new_data = parse_dir_html(new_dir, registration_number)

    if old_data is None:
        print(f"错误: 无法解析源文件: {old_file_path}")
        return
    if new_data is None:
        print(f"错误: 无法解析比较文件: {new_file_path}")
        return

    print("  解析成功")
    print(f"  源文件字段数: {len(old_data)}")
    print(f"  比较文件字段数: {len(new_data)}")
    print("-" * 80)

    # 检查是否有差异
    print("步骤2: 检查是否有差异...")
    has_difference = has_diff(old_data, new_data)
    print(f"  是否有差异: {has_difference}")
    print("-" * 80)

    # 详细比较每个字段
    print("步骤3: 详细比较各字段...")
    diff_fields = []
    same_fields = []

    for k in COMPARE_FIELDS:
        old_val = old_data.get(k)
        new_val = new_data.get(k)
        old_norm = normalize_value(old_val)
        new_norm = normalize_value(new_val)

        if old_norm != new_norm:
            diff_fields.append(k)
            print(f"  [差异] {k}:")
            print(f"    旧值: {repr(old_val)}")
            print(f"    新值: {repr(new_val)}")
            print(f"    标准化旧值: {repr(old_norm)}")
            print(f"    标准化新值: {repr(new_norm)}")
        else:
            same_fields.append(k)

    print(f"\n  有差异的字段数: {len(diff_fields)}")
    print(f"  相同的字段数: {len(same_fields)}")
    print("-" * 80)

    # 构建变更日志行
    print("步骤4: 构建变更日志行...")
    row = build_change_log_row(
        registration_number=registration_number,
        source_dir=old_dir,
        compare_dir=new_dir,
        source_time=source_time,
        compare_time=compare_time,
        old_data=old_data,
        new_data=new_data,
    )

    print("  变更日志行构建完成")
    print(f"  行数据字段数: {len(row)}")
    print("-" * 80)

    # 打印有差异的字段在变更日志行中的值
    print("步骤5: 变更日志行中有差异的字段值...")
    for k in diff_fields:
        old_key = f"{k}_old"
        new_key = f"{k}_new"
        old_row_val = row.get(old_key)
        new_row_val = row.get(new_key)

        print(f"  {k}:")
        print(f"    {old_key}: {repr(old_row_val)}")
        print(f"    {new_key}: {repr(new_row_val)}")

    print("-" * 80)

    # 验证逻辑
    print("步骤6: 验证逻辑...")
    issues = []

    # 验证1: 有差异的字段，至少应该有一个字段不为 None（或者两个都为 None 但原始值不同）
    # 注意：如果两个原始值都是 None 或空字符串，标准化后都是空字符串，应该被认为是相同的
    # 所以有差异的字段，至少应该有一个原始值不为 None 且不为空
    for k in diff_fields:
        old_key = f"{k}_old"
        new_key = f"{k}_new"
        old_row_val = row.get(old_key)
        new_row_val = row.get(new_key)
        old_raw = old_data.get(k)
        new_raw = new_data.get(k)
        
        # 如果两个值都是 None，说明原始值都是 None 或空字符串，这不应该出现在差异字段中
        if old_row_val is None and new_row_val is None:
            # 检查原始值是否真的不同
            if old_raw != new_raw:
                # 这种情况可能是两个都是 None，但标准化后不同（不太可能）
                issues.append(f"{k}: 有差异但 _old 和 _new 都为 None（原始值: {repr(old_raw)} vs {repr(new_raw)}）")

    # 验证2: 相同的字段，_old 和 _new 都应该为 None
    for k in same_fields:
        old_key = f"{k}_old"
        new_key = f"{k}_new"
        if row.get(old_key) is not None or row.get(new_key) is not None:
            issues.append(f"{k}: 相同但 _old 或 _new 不为 None（_old={repr(row.get(old_key))}, _new={repr(row.get(new_key))}）")

    if issues:
        print("  发现问题:")
        for issue in issues:
            print(f"    - {issue}")
    else:
        print("  验证通过: 所有字段的处理逻辑正确")

    print("=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    test_compare_ctr20180508()
