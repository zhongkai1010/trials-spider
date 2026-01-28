"""CDE 数据比较辅助函数

提供数据比较相关的辅助函数，包括值标准化、差异检测、数据解析和行构建等功能。
"""

import json
from pathlib import Path
from typing import Any, Dict

from common.file import get_file_content
from utils.page import parse_from_html

# 参与比对的字段（与 parse_from_html 的键及 cde_trials_change_logs 的 _old/_new 列对应）
# 注意：funding_source 字段在数据库中存在，但 parse_from_html 可能不返回，需要根据实际情况调整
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
    # "funding_source",  # 如果 parse_from_html 不返回此字段，需要注释掉或添加解析逻辑
    "inclusion_criteria",
    "exclusion_criteria",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "trial_status",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
]


def normalize_value(value: Any) -> str:
    """标准化值用于比较（转换为字符串并去除空白）。

    Args:
        value: 要标准化的值，可以是任何类型

    Returns:
        标准化后的字符串（None 转换为空字符串）
    """
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        # 对于列表和字典，转换为 JSON 字符串进行比较
        # 先清理列表/字典中字符串的换行符，然后再序列化
        cleaned_value = _clean_newlines_in_value(value)
        try:
            import orjson

            result = orjson.dumps(cleaned_value).decode("utf-8").strip()
        except ImportError:
            result = json.dumps(cleaned_value, ensure_ascii=False).strip()
        # 清理 JSON 字符串中的换行符（将 \n 替换为空格）
        return result.replace("\\n", " ").replace("\n", " ")
    # 对于字符串和其他类型，去除首尾空白并清理换行符
    result = str(value).strip()
    # 将换行符替换为空格（保留多个空格，后续可以统一处理）
    return result.replace("\n", " ").replace("\r", " ")


def _clean_newlines_in_value(value: Any) -> Any:
    """递归清理值中的换行符（用于列表和字典）。

    Args:
        value: 要清理的值（列表、字典或字符串）

    Returns:
        清理后的值
    """
    if isinstance(value, list):
        return [_clean_newlines_in_value(item) for item in value]
    elif isinstance(value, dict):
        return {k: _clean_newlines_in_value(v) for k, v in value.items()}
    elif isinstance(value, str):
        # 将换行符替换为空格，并去除首尾空白
        return value.replace("\n", " ").replace("\r", " ").strip()
    else:
        return value


def has_diff(old_data: Dict[str, Any], new_data: Dict[str, Any]) -> bool:
    """检查两个数据字典是否有差异。

    Args:
        old_data: 旧数据字典
        new_data: 新数据字典

    Returns:
        如果有差异返回 True，否则返回 False
    """
    for k in COMPARE_FIELDS:
        ov = normalize_value(old_data.get(k))
        nv = normalize_value(new_data.get(k))
        if ov != nv:
            return True
    return False


def parse_dir_html(dir_path: Path, registration_number: str) -> Dict[str, Any] | None:
    """解析子目录下 {registration_number}.html，失败返回 None。

    Args:
        dir_path: 目录路径
        registration_number: 注册号

    Returns:
        解析后的数据字典，失败返回 None
    """
    p = dir_path / f"{registration_number}.html"
    if not p.is_file():
        print(f"文件不存在，文件路径：{p}")
        return None
    try:
        html = get_file_content(str(p), encoding="utf-8")
        return parse_from_html(html)
    except (ValueError, OSError):
        return None


def build_change_log_row(
    registration_number: str,
    source_dir: Path,
    compare_dir: Path,
    source_time: str,
    compare_time: str,
    old_data: Dict[str, Any],
    new_data: Dict[str, Any],
) -> Dict[str, Any]:
    """构建变更日志行数据。

    注意：
    - source_dir/source_time：原目录（较早的日期，例如 20260121）
    - compare_dir/compare_time：比较目录（较晚的日期，例如 20260123）
    - 例如：20260123 比较 20260121，则 source_date=20260121，compare_date=20260123

    Args:
        registration_number: 注册号
        source_dir: 源目录路径
        compare_dir: 比较目录路径
        source_time: 源目录时间（YYYYMMDD）
        compare_time: 比较目录时间（YYYYMMDD）
        old_data: 旧数据字典
        new_data: 新数据字典

    Returns:
        变更日志行数据字典
    """
    source_file_path = str(source_dir / f"{registration_number}.html")
    compare_file_path = str(compare_dir / f"{registration_number}.html")

    row: Dict[str, Any] = {
        "registration_number": registration_number,
        "source_date": source_time,  # 原日期（较早的日期，例如 20260121）
        "compare_date": compare_time,  # 比较日期（较晚的日期，例如 20260123）
        "source_file_path": source_file_path,  # 原文件路径
        "compare_file_path": compare_file_path,  # 比较文件路径
    }
    # 各比较字段：使用标准化值比较是否相等
    # 有差异时：新值和旧值都要写入（无论是否为空）
    # 相同时：两个字段都写 None（表示没有变化）
    for k in COMPARE_FIELDS:
        # 直接从字典获取值（如果字段不存在，get 返回 None）
        old_raw = old_data.get(k)
        new_raw = new_data.get(k)

        # 标准化值用于比较（处理 None、空字符串、空白字符等情况）
        old_normalized = normalize_value(old_raw)
        new_normalized = normalize_value(new_raw)

        # 如果标准化后的值相等，则两个字段都写 None（表示没有变化）
        if old_normalized == new_normalized:
            row[f"{k}_old"] = None
            row[f"{k}_new"] = None
        else:
            # 有差异时，新值和旧值都要写入
            # 处理 old 值
            if old_raw is None:
                row[f"{k}_old"] = None
            elif isinstance(old_raw, str):
                # 字符串类型：去除空白和换行符后存储（如果为空字符串，存储 None）
                cleaned = old_raw.replace("\n", " ").replace("\r", " ").strip()
                row[f"{k}_old"] = cleaned if cleaned else None
            elif isinstance(old_raw, (list, dict)):
                # 列表或字典：转换为 JSON 字符串存储（如果为空，存储 None）
                # 清理 JSON 字符串中的换行符
                cleaned = old_normalized.replace("\\n", " ").replace("\n", " ") if old_normalized else ""
                row[f"{k}_old"] = cleaned if cleaned else None
            else:
                # 其他类型：转换为字符串并去除空白
                stripped = str(old_raw).strip()
                row[f"{k}_old"] = stripped if stripped else None

            # 处理 new 值
            if new_raw is None:
                row[f"{k}_new"] = None
            elif isinstance(new_raw, str):
                # 字符串类型：去除空白和换行符后存储（如果为空字符串，存储 None）
                cleaned = new_raw.replace("\n", " ").replace("\r", " ").strip()
                row[f"{k}_new"] = cleaned if cleaned else None
            elif isinstance(new_raw, (list, dict)):
                # 列表或字典：转换为 JSON 字符串存储（如果为空，存储 None）
                # 清理 JSON 字符串中的换行符
                cleaned = new_normalized.replace("\\n", " ").replace("\n", " ") if new_normalized else ""
                row[f"{k}_new"] = cleaned if cleaned else None
            else:
                # 其他类型：转换为字符串并去除空白
                stripped = str(new_raw).strip()
                row[f"{k}_new"] = stripped if stripped else None
    return row


def save_compared_pair(path: Path, compared_set: set[tuple[str, str]]) -> None:
    """将已比较集合写回 JSON 文件，保留原有其他字段。

    Args:
        path: JSON 文件路径
        compared_set: 已比较的 (source_time, compare_time) 集合
    """
    # 先读取原有数据（如果存在），保留其他字段
    existing_data = {}
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
        except (OSError, json.JSONDecodeError):
            # 如果读取失败，使用空字典
            existing_data = {}

    # 更新 pairs 字段，保留其他字段
    existing_data["pairs"] = [list(p) for p in sorted(compared_set)]

    # 写回文件
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            existing_data,
            f,
            ensure_ascii=False,
            indent=2,
        )
