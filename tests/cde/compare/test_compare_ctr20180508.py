"""测试 CDE 数据比较函数

使用 deepdiff 比较两个解析后的数据，验证差异检测是否正确。
"""

import json
import sys
from pathlib import Path

from deepdiff import DeepDiff

# 添加项目根目录到路径，以便导入模块
project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from apps.cde_trial.utils.page import parse_from_html  # noqa: E402, I001
from common.file import get_file_content  # noqa: E402

# 参与比对的字段（用于过滤只显示这些字段的差异）
COMPARE_FIELDS = [
    "related_registration_number",
    "former_name",
    "popular_title",
    "latest_protocol_version",
    "version_date",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "inclusion_criteria",
    "exclusion_criteria",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "trial_status",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
]


def parse_html_file(file_path: Path) -> dict | None:
    """解析 HTML 文件，返回解析后的数据字典。

    Args:
        file_path: HTML 文件路径

    Returns:
        解析后的数据字典，失败返回 None
    """
    if not file_path.exists():
        return None
    try:
        html = get_file_content(str(file_path), encoding="utf-8")
        return parse_from_html(html)
    except (ValueError, OSError):
        return None


def format_diff_value(value: any) -> str:  # pyright: ignore[reportGeneralTypeIssues]
    """格式化差异值用于显示。

    Args:
        value: 要格式化的值

    Returns:
        格式化后的字符串
    """
    if value is None:
        return "None"
    if isinstance(value, str):
        if len(value) > 200:
            return f"{value[:200]}... (长度: {len(value)})"
        return value
    if isinstance(value, (list, dict)):
        try:
            json_str = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            if len(json_str) > 500:
                return f"{json_str[:500]}... (总长度: {len(json_str)})"
            return json_str
        except Exception:
            return repr(value)
    return repr(value)


def test_compare_ctr20180508():
    """测试比较 CTR20180508 的两个版本文件"""
    # 固定文件路径
    old_file_path = Path(r"D:\药物临床试验登记与信息公示平台\20260123\CTR20231005.html")
    new_file_path = Path(r"D:\药物临床试验登记与信息公示平台\20260124\CTR20231005.html")

    print("=" * 80)
    print("测试 CDE 数据比较函数（使用 deepdiff）")
    print("=" * 80)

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
    old_data = parse_html_file(old_file_path)
    new_data = parse_html_file(new_file_path)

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

    # 使用 deepdiff 进行差异比较
    print("步骤2: 使用 deepdiff 进行差异比较...")
    diff = DeepDiff(old_data, new_data, ignore_order=False, verbose_level=2)

    if not diff:
        print("  无差异：两个数据完全相同")
        print("-" * 80)
        print("=" * 80)
        print("测试完成")
        print("=" * 80)
        return

    print("  发现差异")
    print("-" * 80)

    # 显示所有差异类型
    print("步骤3: 差异类型统计...")
    diff_types = []
    if "dictionary_item_added" in diff:
        diff_types.append(f"新增字段: {len(diff['dictionary_item_added'])} 个")
    if "dictionary_item_removed" in diff:
        diff_types.append(f"删除字段: {len(diff['dictionary_item_removed'])} 个")
    if "values_changed" in diff:
        diff_types.append(f"值变化: {len(diff['values_changed'])} 个")
    if "iterable_item_added" in diff:
        diff_types.append(f"列表项新增: {len(diff['iterable_item_added'])} 个")
    if "iterable_item_removed" in diff:
        diff_types.append(f"列表项删除: {len(diff['iterable_item_removed'])} 个")
    if "type_changes" in diff:
        diff_types.append(f"类型变化: {len(diff['type_changes'])} 个")

    for diff_type in diff_types:
        print(f"  {diff_type}")
    print("-" * 80)

    # 详细显示差异（只显示 COMPARE_FIELDS 中的字段）
    print("步骤4: 详细差异（仅显示参与比对的字段）...")
    compare_field_diffs = []

    # 检查新增的字段
    if "dictionary_item_added" in diff:
        for key in diff["dictionary_item_added"]:
            if key in COMPARE_FIELDS:
                compare_field_diffs.append(("新增", key, None, diff["dictionary_item_added"][key]))

    # 检查删除的字段
    if "dictionary_item_removed" in diff:
        for key in diff["dictionary_item_removed"]:
            if key in COMPARE_FIELDS:
                compare_field_diffs.append(("删除", key, diff["dictionary_item_removed"][key], None))

    # 检查值变化的字段
    if "values_changed" in diff:
        for key, change_info in diff["values_changed"].items():
            if key in COMPARE_FIELDS:
                old_value = change_info.get("old_value")
                new_value = change_info.get("new_value")
                compare_field_diffs.append(("变化", key, old_value, new_value))

    # 检查列表项的变化
    if "iterable_item_added" in diff:
        for key in diff["iterable_item_added"]:
            if key in COMPARE_FIELDS:
                compare_field_diffs.append(("列表新增", key, None, diff["iterable_item_added"][key]))

    if "iterable_item_removed" in diff:
        for key in diff["iterable_item_removed"]:
            if key in COMPARE_FIELDS:
                compare_field_diffs.append(("列表删除", key, diff["iterable_item_removed"][key], None))

    if not compare_field_diffs:
        print("  参与比对的字段中无差异")
    else:
        print(f"  参与比对的字段差异数: {len(compare_field_diffs)}")
        print()
        for diff_type, key, old_val, new_val in compare_field_diffs:
            print(f"  [{diff_type}] {key}:")
            if old_val is not None:
                print(f"    旧值: {format_diff_value(old_val)}")
            if new_val is not None:
                print(f"    新值: {format_diff_value(new_val)}")
            print()

    print("-" * 80)

    # 显示完整的 deepdiff 输出（可选，用于调试）
    print("步骤5: 完整差异详情（deepdiff 原始输出）...")
    print()
    print(json.dumps(diff, ensure_ascii=False, indent=2, default=str))
    print()

    print("-" * 80)
    print("=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    test_compare_ctr20180508()
