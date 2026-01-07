"""
CFDI HTML 解析器单元测试

测试 CFDI 临床试验机构备案 HTML 解析功能。
"""

import json
import os
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from apps.cfdi_parser.utils.html import (
    parse_drug_from_html,
    parse_medical_device_from_html,
    parse_from_html,
)


def test_parse_drug_from_html():
    """测试药物临床试验机构备案 HTML 解析"""
    # 写死的文件路径
    html_file_path = Path(__file__).parent.parent / "data" / "cfdi" / "html" / "药临床机构备字2020000483.html"
    
    if not html_file_path.exists():
        print(f"警告: 测试文件不存在: {html_file_path}")
        return
    
    # 读取 HTML 文件
    html_content = html_file_path.read_text(encoding="utf-8")
    
    # 解析 HTML
    result = parse_drug_from_html(html_content)
    
    # 验证基本字段
    assert "institution_name" in result, "缺少机构名称字段"
    assert result["institution_name"] == "大竹县人民医院", f"机构名称不正确: {result['institution_name']}"
    
    assert "institution_level" in result, "缺少机构级别字段"
    assert result["institution_level"] == "三级", f"机构级别不正确: {result['institution_level']}"
    
    assert "address" in result, "缺少地址字段"
    assert result["address"] == "四川省达州市大竹县青年路99号", f"地址不正确: {result['address']}"
    
    assert "contact_person" in result, "缺少联系人字段"
    assert result["contact_person"] == "刘志寿", f"联系人不正确: {result['contact_person']}"
    
    assert "contact_info" in result, "缺少联系方式字段"
    assert result["contact_info"] == "15228009250", f"联系方式不正确: {result['contact_info']}"
    
    assert "first_registration_time" in result, "缺少备案时间（首次）字段"
    assert result["first_registration_time"] == "2020-07-20", f"备案时间（首次）不正确: {result['first_registration_time']}"
    
    assert "registration_time" in result, "缺少备案时间字段"
    assert result["registration_time"] == "2023-07-24", f"备案时间不正确: {result['registration_time']}"
    
    assert "registration_status" in result, "缺少备案状态字段"
    assert result["registration_status"] == "已备案", f"备案状态不正确: {result['registration_status']}"
    
    # 验证备案专业和主要研究者信息（JSON 数组）
    assert "registered_specialty_and_principal_investigator" in result, "缺少备案专业和主要研究者信息字段"
    specialty_list = json.loads(result["registered_specialty_and_principal_investigator"])
    assert isinstance(specialty_list, list), "备案专业和主要研究者信息应该是列表"
    assert len(specialty_list) > 0, "备案专业和主要研究者信息列表不应为空"
    assert "专业名称" in specialty_list[0], "专业信息应包含专业名称"
    assert "主要研究者" in specialty_list[0], "专业信息应包含主要研究者"
    assert "职称" in specialty_list[0], "专业信息应包含职称"
    assert "专业备案时间" in specialty_list[0], "专业信息应包含专业备案时间"
    
    # 验证监督检查信息（JSON 数组）
    assert "supervision_inspection_info" in result, "缺少监督检查信息字段"
    inspection_list = json.loads(result["supervision_inspection_info"])
    assert isinstance(inspection_list, list), "监督检查信息应该是列表"
    assert len(inspection_list) > 0, "监督检查信息列表不应为空"
    assert "检查日期" in inspection_list[0], "监督检查信息应包含检查日期"
    assert "检查类别" in inspection_list[0], "监督检查信息应包含检查类别"
    assert "监督检查结果" in inspection_list[0], "监督检查信息应包含监督检查结果"
    assert "处理情况" in inspection_list[0], "监督检查信息应包含处理情况"
    
    print("✓ 药物临床试验机构备案 HTML 解析测试通过")


def test_parse_medical_device_from_html():
    """测试医疗器械临床试验机构备案 HTML 解析"""
    # 写死的文件路径
    html_file_path = Path(__file__).parent.parent / "data" / "cfdi" / "html" / "械临机构备201800020.html"
    
    if not html_file_path.exists():
        print(f"警告: 测试文件不存在: {html_file_path}")
        return
    
    # 读取 HTML 文件
    html_content = html_file_path.read_text(encoding="utf-8")
    
    # 解析 HTML
    result = parse_medical_device_from_html(html_content)
    
    # 验证基本字段
    assert "institution_name" in result, "缺少机构名称字段"
    assert result["institution_name"] == "南昌市第一医院（南昌大学第三附属医院）", f"机构名称不正确: {result['institution_name']}"
    
    assert "institution_level" in result, "缺少机构级别字段"
    assert result["institution_level"] == "三级甲等", f"机构级别不正确: {result['institution_level']}"
    
    assert "address" in result, "缺少地址字段"
    assert result["address"] == "江西省南昌市东湖区象山北路128号", f"地址不正确: {result['address']}"
    
    assert "other_address" in result, "缺少其他机构地址字段"
    assert "江西省南昌市东湖区后墙路10号" in result["other_address"], "其他机构地址应包含第一个地址"
    
    assert "contact_person" in result, "缺少联系人字段"
    assert result["contact_person"] == "张慧明", f"联系人不正确: {result['contact_person']}"
    
    assert "contact_info" in result, "缺少联系方式字段"
    assert result["contact_info"] == "0791-88867513", f"联系方式不正确: {result['contact_info']}"
    
    assert "first_registration_time" in result, "缺少备案时间（首次）字段"
    assert result["first_registration_time"] == "", "医疗器械没有备案时间（首次）字段，应为空"
    
    assert "registration_time" in result, "缺少备案时间字段"
    assert result["registration_time"] == "2025-11-24", f"备案时间不正确: {result['registration_time']}"
    
    assert "registration_status" in result, "缺少备案状态字段"
    assert result["registration_status"] == "已备案", f"备案状态不正确: {result['registration_status']}"
    
    # 验证备案专业和主要研究者信息（JSON 数组）
    assert "registered_specialty_and_principal_investigator" in result, "缺少备案专业和主要研究者信息字段"
    specialty_list = json.loads(result["registered_specialty_and_principal_investigator"])
    assert isinstance(specialty_list, list), "备案专业和主要研究者信息应该是列表"
    assert len(specialty_list) > 0, "备案专业和主要研究者信息列表不应为空"
    assert "专业名称" in specialty_list[0], "专业信息应包含专业名称"
    assert "主要研究者" in specialty_list[0], "专业信息应包含主要研究者"
    assert "职称" in specialty_list[0], "专业信息应包含职称"
    # 医疗器械没有专业备案时间字段
    assert "专业备案时间" not in specialty_list[0], "医疗器械专业信息不应包含专业备案时间"
    
    # 验证监督检查信息（JSON 数组，应为空）
    assert "supervision_inspection_info" in result, "缺少监督检查信息字段"
    inspection_list = json.loads(result["supervision_inspection_info"])
    assert isinstance(inspection_list, list), "监督检查信息应该是列表"
    assert len(inspection_list) == 0, "医疗器械没有监督检查信息，应为空列表"
    
    print("✓ 医疗器械临床试验机构备案 HTML 解析测试通过")


def test_parse_from_html_with_drug():
    """测试 parse_from_html 函数（药物类型）"""
    # 写死的文件路径
    html_file_path = Path(__file__).parent.parent / "data" / "cfdi" / "html" / "药临床机构备字2020000483.html"
    
    if not html_file_path.exists():
        print(f"警告: 测试文件不存在: {html_file_path}")
        return
    
    # 读取 HTML 文件
    html_content = html_file_path.read_text(encoding="utf-8")
    
    # 解析 HTML（使用 parse_from_html）
    result = parse_from_html(html_content, "药临床机构备字2020000483")
    
    # 验证基本字段
    assert "institution_name" in result, "缺少机构名称字段"
    assert result["institution_name"] == "大竹县人民医院", f"机构名称不正确: {result['institution_name']}"
    
    print("✓ parse_from_html（药物类型）测试通过")


def test_parse_from_html_with_medical_device():
    """测试 parse_from_html 函数（医疗器械类型）"""
    # 写死的文件路径
    html_file_path = Path(__file__).parent.parent / "data" / "cfdi" / "html" / "械临机构备201800020.html"
    
    if not html_file_path.exists():
        print(f"警告: 测试文件不存在: {html_file_path}")
        return
    
    # 读取 HTML 文件
    html_content = html_file_path.read_text(encoding="utf-8")
    
    # 解析 HTML（使用 parse_from_html）
    result = parse_from_html(html_content, "械临机构备201800020")
    
    # 验证基本字段
    assert "institution_name" in result, "缺少机构名称字段"
    assert result["institution_name"] == "南昌市第一医院（南昌大学第三附属医院）", f"机构名称不正确: {result['institution_name']}"
    
    print("✓ parse_from_html（医疗器械类型）测试通过")


def test_parse_from_html_with_invalid_registration_number():
    """测试 parse_from_html 函数（无效备案号）"""
    html_content = "<html><body>test</body></html>"
    
    try:
        parse_from_html(html_content, "无效备案号123")
        assert False, "应该抛出 ValueError 异常"
    except ValueError as e:
        assert "无法识别备案号类型" in str(e), f"错误信息不正确: {e}"
        print("✓ parse_from_html（无效备案号）测试通过")


if __name__ == "__main__":
    print("=" * 60)
    print("CFDI HTML 解析器单元测试")
    print("=" * 60)
    
    try:
        test_parse_drug_from_html()
        test_parse_medical_device_from_html()
        test_parse_from_html_with_drug()
        test_parse_from_html_with_medical_device()
        test_parse_from_html_with_invalid_registration_number()
        
        print("\n" + "=" * 60)
        print("所有测试通过！")
        print("=" * 60)
    except AssertionError as e:
        print(f"\n❌ 测试失败: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 测试异常: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

