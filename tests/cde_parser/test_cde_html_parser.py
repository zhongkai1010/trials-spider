"""
CDE 页面 HTML 解析器测试脚本

调用 apps/cde/utils/page.py 的 parse_from_html，解析 CDE 格式 HTML，
并打印全部解析结果。使用 tests/cde_parser/CTR20161035.html 作为测试文件。
"""

import json
import sys
import traceback
from pathlib import Path

# 添加项目根目录到路径（必须在导入 apps 模块之前）
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.cde.utils.page import parse_from_html  # noqa: E402

# parse_from_html 返回的 JSON 编码字段（orjson.dumps 的字符串，需 json.loads 美化打印）
_JSON_FIELDS = frozenset({
    "applicant_name",
    "inclusion_criteria",
    "exclusion_criteria",
    "test_drug",
    "control_drug",
    "primary_endpoints",
    "secondary_endpoints",
    "principal_investigator_info",
    "participating_institutions_info",
    "ethics_committee_info",
    "clinical_trial_results_summary",
})

# 按 create_project 分组的字段（便于阅读，试验人数单独优先打印）
_FIELD_GROUPS = {
    "试验人数": [
        "target_enrollment",
        "current_enrollment",
        "total_actual_enrollment",
        "target_enrollment_domestic",
        "target_enrollment_foreign",
        "current_enrollment_domestic",
        "current_enrollment_foreign",
        "total_actual_enrollment_domestic",
        "total_actual_enrollment_foreign",
    ],
    "基本信息": [
        "first_public_info_date",
        "registration_number",
        "related_registration_number",
        "drug_name",
        "former_name",
        "drug_type",
        "acceptance_number",
        "indication",
        "professional_title",
        "popular_title",
        "trial_protocol_number",
        "latest_protocol_version",
        "version_date",
        "combined_medication",
    ],
    "申请人/联系人": [
        "applicant_name",
        "contact_name",
        "contact_landline",
        "contact_mobile",
        "contact_email",
        "contact_address",
        "contact_zip_code",
    ],
    "试验设计": [
        "trial_purpose",
        "trial_classification",
        "trial_phase",
        "design_type",
        "randomization",
        "blinding",
        "trial_scope",
    ],
    "受试者": [
        "age",
        "gender",
        "healthy_volunteers",
        "inclusion_criteria",
        "exclusion_criteria",
    ],
    "试验药物与终点": [
        "test_drug",
        "control_drug",
        "primary_endpoints",
        "secondary_endpoints",
    ],
    "其他试验信息": [
        "data_monitoring_committee",
        "insurance_for_subjects",
    ],
    "研究者与机构": [
        "principal_investigator_info",
        "participating_institutions_info",
    ],
    "伦理与状态": [
        "ethics_committee_info",
        "trial_status",
        "trial_status_desc",
    ],
    "日期": [
        "first_consent_date_domestic",
        "first_consent_date_foreign",
        "first_enrollment_date_domestic",
        "first_enrollment_date_foreign",
        "completion_date_domestic",
        "completion_date_foreign",
    ],
    "结果": [
        "clinical_trial_results_summary",
    ],
}


def _fmt_value(value, field: str, truncate_at: int = 200):
    """格式化单个字段值：空/None、长文本截断、JSON 美化。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return "(空)"
    if field in _JSON_FIELDS and value:
        try:
            obj = json.loads(value) if isinstance(value, str) else value
            s = json.dumps(obj, ensure_ascii=False, indent=2)
            return s if len(s) <= truncate_at else s[:truncate_at] + "\n  ... (已截断)"
        except (json.JSONDecodeError, TypeError, ValueError):
            pass
    s = str(value)
    return s if len(s) <= truncate_at else s[:truncate_at] + "..."


def main():
    """主函数：读取 CTR20161035.html，调用 parse_from_html，打印全部内容。"""
    html_file = Path(__file__).parent / "CTR20161035.html"

    if not html_file.exists():
        print(f"错误: 文件不存在: {html_file}")
        return

    print(f"正在读取: {html_file}")
    try:
        with open(html_file, "r", encoding="utf-8") as f:
            html_content = f.read()
    except OSError as e:
        print(f"错误: 读取失败: {e}")
        return

    print(f"文件大小: {len(html_content)} 字符")
    print("=" * 80)

    print("开始解析 HTML（apps.cde.utils.page.parse_from_html）...")
    try:
        data = parse_from_html(html_content)
        print("解析成功")
    except Exception as e:
        print(f"错误: 解析失败: {e}")
        traceback.print_exc()
        return

    print("=" * 80)
    print("解析结果（全部内容）")
    print("=" * 80)

    for group_name, fields in _FIELD_GROUPS.items():
        print(f"\n【{group_name}】")
        print("-" * 80)
        for field in fields:
            value = data.get(field)
            display = _fmt_value(value, field)
            print(f"  {field}:\n{display}" if "\n" in display else f"  {field}: {display}")

    # 统计
    print("\n" + "=" * 80)
    print("统计")
    print("-" * 80)
    print(f"  总字段数: {len(data)}")
    non = sum(1 for v in data.values() if v is not None and str(v).strip())
    print(f"  非空字段数: {non}")
    print(f"  空字段数: {len(data) - non}")

    # JSON 字段完整展开（不再截断）
    print("\n" + "=" * 80)
    print("JSON 字段完整内容")
    print("=" * 80)
    for field in _JSON_FIELDS:
        value = data.get(field)
        print(f"\n  {field}:")
        if not value:
            print("    (空)")
            continue
        try:
            obj = json.loads(value) if isinstance(value, str) else value
            print(json.dumps(obj, ensure_ascii=False, indent=4))
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            print(f"    (JSON 解析失败: {e})")
            print(f"    原始: {value[:500]}{'...' if len(str(value)) > 500 else ''}")


if __name__ == "__main__":
    main()
