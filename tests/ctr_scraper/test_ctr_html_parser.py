"""
CTR HTML 解析器测试脚本

测试 apps/ctr_parser/utils/html.py 中的 parse_from_html 函数
"""

import json
import sys
from pathlib import Path

# 添加项目根目录到路径（必须在导入 apps 模块之前）
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# 导入解析函数（必须在 sys.path 设置之后）
from apps.ctr_parser.utils.html import parse_from_html  # noqa: E402


def main():
    """主函数：读取 HTML 文件并解析"""
    # HTML 文件路径
    html_file = Path(__file__).parent / "ChiCTR2400095053.html"

    if not html_file.exists():
        print(f"错误: 文件不存在: {html_file}")
        return

    # 读取 HTML 文件
    print(f"正在读取文件: {html_file}")
    try:
        with open(html_file, "r", encoding="utf-8") as f:
            html_content = f.read()
    except Exception as e:
        print(f"错误: 读取文件失败: {e}")
        return

    print(f"文件大小: {len(html_content)} 字符")
    print("=" * 80)

    # 解析 HTML
    print("开始解析 HTML...")
    try:
        data = parse_from_html(html_content)
        print("解析成功!")
        print("=" * 80)
    except Exception as e:
        print(f"错误: 解析失败: {e}")
        import traceback

        traceback.print_exc()
        return

    # 打印解析结果
    print("\n解析结果:")
    print("=" * 80)

    # 按字段分组打印
    field_groups = {
        "基本信息": [
            "registration_number",
            "last_refreshed_date",
            "registration_date",
            "registration_status",
            "registration_status_en",
            "public_title",
            "public_title_en",
            "english_acronym",
            "english_acronym_en",
            "scientific_title",
            "scientific_title_en",
            "study_subject_id",
        ],
        "联系人信息": [
            "applicant",
            "applicant_en",
            "study_leader",
            "study_leader_en",
            "applicant_phone",
            "study_leader_phone",
            "applicant_fax",
            "study_leader_fax",
            "applicant_email",
            "study_leader_email",
            "applicant_website",
            "study_leader_website",
            "applicant_address",
            "applicant_address_en",
            "study_leader_address",
            "study_leader_address_en",
            "applicant_postcode",
            "study_leader_postcode",
            "applicant_institution",
            "applicant_institution_en",
            "leader_affiliation",
            "leader_affiliation_en",
        ],
        "伦理委员会信息": [
            "ethic_committee_approved",
            "ethic_committee_approved_en",
            "ethic_committee_no",
            "ethic_committee_file",
            "ethic_committee_name",
            "ethic_committee_name_en",
            "ethic_committee_approval_date",
            "ethic_committee_contact_name",
            "ethic_committee_contact_name_en",
            "ethic_committee_contact_address",
            "ethic_committee_contact_address_en",
            "ethic_committee_contact_phone",
            "ethic_committee_contact_email",
        ],
        "研究信息": [
            "primary_sponsor",
            "primary_sponsor_en",
            "primary_sponsor_address",
            "primary_sponsor_address_en",
            "secondary_sponsor",
            "funding_source",
            "funding_source_en",
            "target_disease",
            "target_disease_en",
            "target_disease_code",
            "target_disease_code_en",
            "study_type",
            "study_type_en",
            "study_phase",
            "study_phase_en",
            "study_design",
            "study_design_en",
            "study_objectives",
            "study_objectives_en",
            "treatment_description",
            "treatment_description_en",
            "inclusion_criteria",
            "inclusion_criteria_en",
            "exclusion_criteria",
            "exclusion_criteria_en",
        ],
        "时间信息": [
            "study_execution_start_time",
            "study_execution_end_time",
            "recruiting_start_time",
            "recruiting_end_time",
        ],
        "JSON 数据": [
            "interventions",
            "recruitment_locations",
            "outcomes",
            "sample_collection",
        ],
        "研究对象信息": [
            "recruiting_status",
            "recruiting_status_en",
            "participant_age",
            "gender",
            "randomization_method",
            "randomization_method_en",
        ],
        "其他信息": [
            "result_publication",
            "blinding",
            "blinding_en",
            "final_results",
            "final_results_en",
            "ipd_sharing",
            "ipd_sharing_method",
            "ipd_sharing_method_en",
            "data_management",
            "data_management_en",
            "safety_committee",
            "safety_committee_en",
        ],
    }

    for group_name, fields in field_groups.items():
        print(f"\n【{group_name}】")
        print("-" * 80)
        for field in fields:
            value = data.get(field, "")
            if isinstance(value, str) and len(value) > 100:
                # 长文本截断显示
                display_value = value[:100] + "..."
            else:
                display_value = value

            # JSON 字段格式化显示
            if field in [
                "interventions",
                "recruitment_locations",
                "outcomes",
                "sample_collection",
                "secondary_sponsor",
            ]:
                if value:
                    try:
                        json_data = (
                            json.loads(value) if isinstance(value, str) else value
                        )
                        display_value = json.dumps(
                            json_data, ensure_ascii=False, indent=2
                        )
                    except (json.JSONDecodeError, TypeError, ValueError):
                        display_value = value
                else:
                    display_value = "(空)"

            print(f"  {field}: {display_value}")

    # 打印统计信息
    print("\n" + "=" * 80)
    print("统计信息:")
    print(f"  总字段数: {len(data)}")
    non_empty_count = sum(1 for v in data.values() if v and str(v).strip())
    print(f"  非空字段数: {non_empty_count}")
    empty_count = len(data) - non_empty_count
    print(f"  空字段数: {empty_count}")

    # 打印 JSON 字段的详细信息
    json_fields = [
        "interventions",
        "recruitment_locations",
        "outcomes",
        "sample_collection",
        "secondary_sponsor",
    ]
    print("\n" + "=" * 80)
    print("JSON 字段详细信息:")
    for field in json_fields:
        value = data.get(field, "")
        if value:
            try:
                json_data = json.loads(value) if isinstance(value, str) else value
                if isinstance(json_data, list):
                    print(f"\n  {field}: 数组，包含 {len(json_data)} 项")
                    for idx, item in enumerate(json_data, 1):
                        print(f"    [{idx}] {json.dumps(item, ensure_ascii=False)}")
                elif isinstance(json_data, dict):
                    print(f"\n  {field}: 对象")
                    print(f"    {json.dumps(json_data, ensure_ascii=False, indent=4)}")
            except (json.JSONDecodeError, TypeError, ValueError) as e:
                print(f"\n  {field}: JSON 解析失败 - {e}")
        else:
            print(f"\n  {field}: (空)")


if __name__ == "__main__":
    main()
