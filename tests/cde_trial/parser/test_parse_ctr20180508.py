"""测试 CDE HTML 解析函数

解析指定的 HTML 文件，打印解析出来的所有数据。
"""

import json
import sys
from pathlib import Path

# 添加项目根目录到路径，以便导入模块
project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from apps.cde_trial.utils.page import parse_from_html  # noqa: E402, I001
from common.file import get_file_content  # noqa: E402

# 字段名到中文的映射
FIELD_NAME_MAP = {
    "registration_number": "注册号",
    "first_public_info_date": "首次公示信息日期",
    "related_registration_number": "相关登记号",
    "drug_name": "药物名称",
    "former_name": "曾用名",
    "drug_type": "药物类型",
    "acceptance_number": "受理号",
    "indication": "适应症",
    "professional_title": "专业名称",
    "popular_title": "通俗名称",
    "trial_protocol_number": "试验方案编号",
    "latest_protocol_version": "最新方案版本号",
    "version_date": "版本日期",
    "combined_medication": "联合用药",
    "applicant_name": "申请人名称",
    "contact_name": "联系人姓名",
    "contact_landline": "联系人座机",
    "contact_mobile": "联系人手机",
    "contact_email": "联系人邮箱",
    "contact_address": "联系人地址",
    "contact_zip_code": "联系人邮编",
    "trial_purpose": "试验目的",
    "trial_classification": "试验分类",
    "trial_phase": "试验分期",
    "design_type": "设计类型",
    "randomization": "随机化",
    "blinding": "盲法",
    "trial_scope": "试验范围",
    "age": "年龄",
    "gender": "性别",
    "healthy_volunteers": "健康受试者",
    "inclusion_criteria": "入选标准",
    "exclusion_criteria": "排除标准",
    "test_drug": "试验药",
    "control_drug": "对照药",
    "primary_endpoints": "主要终点指标",
    "secondary_endpoints": "次要终点指标",
    "data_monitoring_committee": "数据监查委员会",
    "insurance_for_subjects": "受试者保险",
    "principal_investigator_info": "主要研究者信息",
    "participating_institutions_info": "参与机构信息",
    "ethics_committee_info": "伦理委员会信息",
    "trial_status": "状态",
    "trial_status_desc": "状态描述",
    "target_enrollment_domestic": "目标入组人数（国内）",
    "target_enrollment_foreign": "目标入组人数（国外）",
    "current_enrollment_domestic": "当前入组人数（国内）",
    "current_enrollment_foreign": "当前入组人数（国外）",
    "total_actual_enrollment_domestic": "总实际入组人数（国内）",
    "total_actual_enrollment_foreign": "总实际入组人数（国外）",
    "target_enrollment": "目标入组人数",
    "current_enrollment": "当前入组人数",
    "total_actual_enrollment": "总实际入组人数",
    "first_consent_date_domestic": "首次知情同意日期（国内）",
    "first_consent_date_foreign": "首次知情同意日期（国外）",
    "first_enrollment_date_domestic": "首次入组日期（国内）",
    "first_enrollment_date_foreign": "首次入组日期（国外）",
    "completion_date_domestic": "完成日期（国内）",
    "completion_date_foreign": "完成日期（国外）",
    "clinical_trial_results_summary": "临床试验结果摘要",
    "funding_source": "资金来源",
}


def get_field_display_name(key: str) -> str:
    """获取字段的中文显示名称"""
    return FIELD_NAME_MAP.get(key, key)


_VERBOSE_LIST_FIELDS = {
    "inclusion_criteria",
    "exclusion_criteria",
    "principal_investigator_info",
    "participating_institutions_info",
}


def _try_parse_json(value: str) -> object | None:
    """尝试把字符串解析为 JSON；失败返回 None。"""
    s = value.strip()
    if not s:
        return None
    # 只对看起来像 JSON 的字符串尝试解析，避免误判普通文本
    if not ((s.startswith("[") and s.endswith("]")) or (s.startswith("{") and s.endswith("}"))):
        return None
    try:
        return json.loads(s)
    except Exception:
        return None


def _print_list_items(field_name_cn: str, items: list) -> None:
    """逐条打印列表内容（支持 str / dict / 其他类型）。"""
    print(f"  {field_name_cn}：共 {len(items)} 条")
    for idx, item in enumerate(items, 1):
        if item is None:
            print(f"    - {idx}. 无")
        elif isinstance(item, str):
            # 单条过长则截断，避免刷屏
            if len(item) > 300:
                print(f"    - {idx}. {item[:300]}... (长度: {len(item)})")
            else:
                print(f"    - {idx}. {item}")
        elif isinstance(item, dict):
            # 字典：单行输出（一个字典占一行，便于复制/比对）
            try:
                json_str = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
                print(f"    - {idx}. {json_str}")
            except Exception:
                print(f"    - {idx}. {repr(item)}")
        else:
            print(f"    - {idx}. {repr(item)}")


def test_parse_ctr20180508():
    """测试解析 CTR20180508 HTML 文件"""
    # 固定文件路径
    html_file_path = Path(r"D:\projects\trials\trials-spider\tests\cde_trial\parser\CTR20161074.html")

    print("=" * 80)
    print("测试 CDE HTML 解析函数")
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

    # 解析 HTML
    print("步骤2: 解析 HTML 内容...")
    try:
        parsed_data = parse_from_html(html_content)
        if parsed_data is None:
            print("  错误: 解析返回 None")
            return
        print(f"  解析成功，字段数: {len(parsed_data)}")
    except Exception as e:
        print(f"  错误: 解析失败: {e}")
        import traceback

        traceback.print_exc()
        return

    print("-" * 80)

    # 打印所有解析出来的数据
    print("步骤3: 解析出来的所有数据...")
    print()

    # 按字段名排序后打印
    sorted_keys = sorted(parsed_data.keys())
    for key in sorted_keys:
        value = parsed_data[key]
        field_name_cn = get_field_display_name(key)

        # 重点字段：如果是列表/字典，或字符串但内容为 JSON（如 '["a","b"]'），则循环打印
        if key in _VERBOSE_LIST_FIELDS:
            if isinstance(value, list):
                _print_list_items(field_name_cn, value)
                continue
            if isinstance(value, dict):
                # dict 按 JSON 美化打印
                try:
                    json_str = json.dumps(value, ensure_ascii=False, indent=2)
                    print(f"  {field_name_cn}：")
                    for line in json_str.split("\n"):
                        print(f"    {line}")
                except Exception as e:
                    print(f"  {field_name_cn}：{repr(value)} (JSON 序列化失败: {e})")
                continue
            if isinstance(value, str):
                parsed_json = _try_parse_json(value)
                if isinstance(parsed_json, list):
                    _print_list_items(field_name_cn, parsed_json)
                    continue
                if isinstance(parsed_json, dict):
                    try:
                        json_str = json.dumps(parsed_json, ensure_ascii=False, indent=2)
                        print(f"  {field_name_cn}：")
                        for line in json_str.split("\n"):
                            print(f"    {line}")
                    except Exception as e:
                        print(f"  {field_name_cn}：{repr(parsed_json)} (JSON 序列化失败: {e})")
                    continue
                # 非 JSON 的普通字符串：仍然按字符串逻辑输出（但不截断太短的）

        # 根据值的类型格式化输出
        if value is None:
            print(f"  {field_name_cn}：无")
        elif isinstance(value, str):
            # 字符串类型：如果太长，截断显示
            if len(value) > 100:
                print(f"  {field_name_cn}：{value[:100]}... (长度: {len(value)})")
            else:
                print(f"  {field_name_cn}：{value}")
        elif isinstance(value, (list, dict)):
            # 列表或字典：转换为 JSON 字符串显示
            try:
                json_str = json.dumps(value, ensure_ascii=False, indent=2)
                if len(json_str) > 500:
                    print(f"  {field_name_cn}：")
                    print(f"    {json_str[:500]}... (总长度: {len(json_str)})")
                else:
                    print(f"  {field_name_cn}：")
                    # 每行添加缩进
                    for line in json_str.split("\n"):
                        print(f"    {line}")
            except Exception as e:
                print(f"  {field_name_cn}：{repr(value)} (JSON 序列化失败: {e})")
        elif isinstance(value, (int, float)):
            print(f"  {field_name_cn}：{value}")
        else:
            print(f"  {field_name_cn}：{repr(value)}")

    print()
    print("-" * 80)

    # 统计信息
    print("步骤4: 数据统计...")
    none_count = sum(1 for v in parsed_data.values() if v is None)
    str_count = sum(1 for v in parsed_data.values() if isinstance(v, str))
    list_count = sum(1 for v in parsed_data.values() if isinstance(v, list))
    dict_count = sum(1 for v in parsed_data.values() if isinstance(v, dict))
    int_count = sum(1 for v in parsed_data.values() if isinstance(v, int))
    other_count = len(parsed_data) - none_count - str_count - list_count - dict_count - int_count

    print(f"  总字段数: {len(parsed_data)}")
    print(f"  None 值: {none_count}")
    print(f"  字符串: {str_count}")
    print(f"  列表: {list_count}")
    print(f"  字典: {dict_count}")
    print(f"  整数: {int_count}")
    print(f"  其他类型: {other_count}")

    print("-" * 80)

    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    test_parse_ctr20180508()
