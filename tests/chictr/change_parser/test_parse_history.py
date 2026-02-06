"""测试历史版本详情页HTML解析功能

使用 parser_history.py 解析HTML文件，并打印所有解析结果（中文描述）
"""

import json
from pathlib import Path

from apps.chictr.utils.parser_history import parse_history_detail_html


def print_field(label: str, value: str, is_json: bool = False):
    """打印字段，格式化输出（完整打印，不截断）"""
    if is_json:
        if not value or value.strip() == "":
            print(f"  {label}: (空)")
            return
        try:
            data = json.loads(value)
            if isinstance(data, list):
                print(f"  {label}: 共 {len(data)} 项")
                for i, item in enumerate(data, 1):
                    print(f"    [{i}] {json.dumps(item, ensure_ascii=False)}")
            elif isinstance(data, dict):
                print(f"  {label}: 对象（包含 {len(data)} 个字段）")
                for key, val in data.items():
                    print(f"    {key}: {val}")
            else:
                print(f"  {label}: {data}")
        except (json.JSONDecodeError, TypeError):
            print(f"  {label}: {value}")
    else:
        display_value = value if value else "(空)"
        print(f"  {label}: {display_value}")


def main():
    """主函数：解析HTML并打印结果"""
    # HTML文件路径
    html_file = Path(__file__).parent / "2022_01_04_ChiCTR2200055235.html"

    if not html_file.exists():
        print(f"错误：文件不存在 - {html_file}")
        return

    print("=" * 80)
    print("历史版本详情页HTML解析测试")
    print("=" * 80)
    print(f"文件: {html_file.name}")
    print("=" * 80)

    # 读取HTML文件
    try:
        with open(html_file, "r", encoding="utf-8") as f:
            html_content = f.read()
        print(f"文件大小: {len(html_content)} 字符")
    except Exception as e:
        print(f"错误：无法读取文件 - {e}")
        return

    # 解析HTML
    print("\n开始解析...")
    try:
        result = parse_history_detail_html(html_content)
        print(f"解析完成！共解析 {len(result)} 个字段\n")
    except Exception as e:
        print(f"错误：解析失败 - {e}")
        import traceback

        traceback.print_exc()
        return

    # 打印解析结果（按文档中的分类）
    print("=" * 80)
    print("解析结果（按字段分类）")
    print("=" * 80)

    # 1. 基本信息字段
    print("\n【基本信息】")
    print_field("注册号", result.get("registration_number", ""))
    print_field("最后刷新日期", result.get("last_refreshed_date", ""))
    print_field("注册日期", result.get("registration_date", ""))
    print_field("注册状态", result.get("registration_status", ""))
    print_field("注册状态（英文）", result.get("registration_status_en", ""))

    # 2. 标题相关字段
    print("\n【标题信息】")
    print_field("公开标题", result.get("public_title", ""))
    print_field("公开标题（英文）", result.get("public_title_en", ""))
    print_field("英文缩写", result.get("english_acronym", ""))
    print_field("英文缩写（英文）", result.get("english_acronym_en", ""))
    print_field("科学标题", result.get("scientific_title", ""))
    print_field("科学标题（英文）", result.get("scientific_title_en", ""))
    print_field("研究主题ID", result.get("study_subject_id", ""))

    # 3. 申请人信息字段
    print("\n【申请人信息】")
    print_field("申请人", result.get("applicant", ""))
    print_field("申请人（英文）", result.get("applicant_en", ""))
    print_field("申请人电话", result.get("applicant_phone", ""))
    print_field("申请人传真", result.get("applicant_fax", ""))
    print_field("申请人邮箱", result.get("applicant_email", ""))
    print_field("申请人网站", result.get("applicant_website", ""))
    print_field("申请人地址", result.get("applicant_address", ""))
    print_field("申请人地址（英文）", result.get("applicant_address_en", ""))
    print_field("申请人邮编", result.get("applicant_postcode", ""))
    print_field("申请人机构", result.get("applicant_institution", ""))
    print_field("申请人机构（英文）", result.get("applicant_institution_en", ""))

    # 4. 研究负责人信息字段
    print("\n【研究负责人信息】")
    print_field("研究负责人", result.get("study_leader", ""))
    print_field("研究负责人（英文）", result.get("study_leader_en", ""))
    print_field("研究负责人电话", result.get("study_leader_phone", ""))
    print_field("研究负责人传真", result.get("study_leader_fax", ""))
    print_field("研究负责人邮箱", result.get("study_leader_email", ""))
    print_field("研究负责人网站", result.get("study_leader_website", ""))
    print_field("研究负责人地址", result.get("study_leader_address", ""))
    print_field("研究负责人地址（英文）", result.get("study_leader_address_en", ""))
    print_field("研究负责人邮编", result.get("study_leader_postcode", ""))
    print_field("负责人单位", result.get("leader_affiliation", ""))
    print_field("负责人单位（英文）", result.get("leader_affiliation_en", ""))

    # 5. 伦理委员会信息字段
    print("\n【伦理委员会信息】")
    print_field("伦理委员会批准", result.get("ethic_committee_approved", ""))
    print_field("伦理委员会批准（英文）", result.get("ethic_committee_approved_en", ""))
    print_field("伦理委员会批件文号", result.get("ethic_committee_no", ""))
    print_field("伦理委员会批件附件", result.get("ethic_committee_file", ""))
    print_field("伦理委员会名称", result.get("ethic_committee_name", ""))
    print_field("伦理委员会名称（英文）", result.get("ethic_committee_name_en", ""))
    print_field("伦理委员会批准日期", result.get("ethic_committee_approval_date", ""))
    print_field("伦理委员会联系人", result.get("ethic_committee_contact_name", ""))
    print_field("伦理委员会联系人（英文）", result.get("ethic_committee_contact_name_en", ""))
    print_field("伦理委员会联系地址", result.get("ethic_committee_contact_address", ""))
    print_field("伦理委员会联系地址（英文）", result.get("ethic_committee_contact_address_en", ""))
    print_field("伦理委员会联系电话", result.get("ethic_committee_contact_phone", ""))
    print_field("伦理委员会联系邮箱", result.get("ethic_committee_contact_email", ""))

    # 6. 赞助商和资金来源字段
    print("\n【赞助商和资金来源】")
    print_field("主要赞助商", result.get("primary_sponsor", ""))
    print_field("主要赞助商（英文）", result.get("primary_sponsor_en", ""))
    print_field("主要赞助商地址", result.get("primary_sponsor_address", ""))
    print_field("主要赞助商地址（英文）", result.get("primary_sponsor_address_en", ""))
    print_field("试验主办单位", result.get("secondary_sponsor", ""), is_json=True)
    print_field("资金来源", result.get("funding_source", ""))
    print_field("资金来源（英文）", result.get("funding_source_en", ""))

    # 7. 研究相关信息字段
    print("\n【研究相关信息】")
    print_field("目标疾病", result.get("target_disease", ""))
    print_field("目标疾病（英文）", result.get("target_disease_en", ""))
    print_field("目标疾病代码", result.get("target_disease_code", ""))
    print_field("目标疾病代码（英文）", result.get("target_disease_code_en", ""))
    print_field("研究类型", result.get("study_type", ""))
    print_field("研究类型（英文）", result.get("study_type_en", ""))
    print_field("研究阶段", result.get("study_phase", ""))
    print_field("研究阶段（英文）", result.get("study_phase_en", ""))
    print_field("研究设计", result.get("study_design", ""))
    print_field("研究设计（英文）", result.get("study_design_en", ""))
    print_field("研究目标", result.get("study_objectives", ""))
    print_field("研究目标（英文）", result.get("study_objectives_en", ""))
    print_field("治疗描述", result.get("treatment_description", ""))
    print_field("治疗描述（英文）", result.get("treatment_description_en", ""))
    print_field("纳入标准", result.get("inclusion_criteria", ""))
    print_field("纳入标准（英文）", result.get("inclusion_criteria_en", ""))
    print_field("排除标准", result.get("exclusion_criteria", ""))
    print_field("排除标准（英文）", result.get("exclusion_criteria_en", ""))

    # 8. 时间相关字段
    print("\n【时间信息】")
    print_field("研究执行开始时间", result.get("study_execution_start_time", ""))
    print_field("研究执行结束时间", result.get("study_execution_end_time", ""))
    print_field("招募开始时间", result.get("recruiting_start_time", ""))
    print_field("招募结束时间", result.get("recruiting_end_time", ""))

    # 9. JSON格式字段
    print("\n【JSON格式字段】")
    print_field("干预措施", result.get("interventions", ""), is_json=True)
    print_field("招募地点", result.get("recruitment_locations", ""), is_json=True)
    print_field("测量指标", result.get("outcomes", ""), is_json=True)
    print_field("样本收集", result.get("sample_collection", ""), is_json=True)

    # 10. 其他研究信息字段
    print("\n【其他研究信息】")
    print_field("招募状态", result.get("recruiting_status", ""))
    print_field("招募状态（英文）", result.get("recruiting_status_en", ""))
    print_field("参与者年龄", result.get("participant_age", ""))
    print_field("性别", result.get("gender", ""))
    print_field("随机化方法", result.get("randomization_method", ""))
    print_field("随机化方法（英文）", result.get("randomization_method_en", ""))
    print_field("结果发布", result.get("result_publication", ""))
    print_field("盲法", result.get("blinding", ""))
    print_field("盲法（英文）", result.get("blinding_en", ""))
    print_field("最终结果", result.get("final_results", ""))
    print_field("最终结果（英文）", result.get("final_results_en", ""))
    print_field("个人数据共享", result.get("ipd_sharing", ""))
    print_field("个人数据共享方法", result.get("ipd_sharing_method", ""))
    print_field("个人数据共享方法（英文）", result.get("ipd_sharing_method_en", ""))
    print_field("数据管理", result.get("data_management", ""))
    print_field("数据管理（英文）", result.get("data_management_en", ""))
    print_field("数据与安全监察委员会", result.get("safety_committee", ""))
    print_field("数据与安全监察委员会（英文）", result.get("safety_committee_en", ""))

    # 统计信息
    print("\n" + "=" * 80)
    print("统计信息")
    print("=" * 80)
    total_fields = len(result)
    non_empty_fields = sum(1 for v in result.values() if v and v.strip())
    empty_fields = total_fields - non_empty_fields
    print(f"总字段数: {total_fields}")
    print(f"有值字段数: {non_empty_fields}")
    print(f"空字段数: {empty_fields}")
    print(f"填充率: {non_empty_fields / total_fields * 100:.1f}%")

    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    main()
