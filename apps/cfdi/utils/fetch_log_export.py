"""CFDI 验证记录 HTML 导出工具."""

from __future__ import annotations

from pathlib import Path

from apps.cfdi.utils.page import get_registration_number_from_html


def resolve_registration_number(raw_text: str) -> str:
    """从官网原始 HTML 文本解析备案号。

    Args:
        raw_text: ``remote_raw_text`` 字段内容。

    Returns:
        备案号；无法解析时返回空字符串。
    """
    text = (raw_text or "").strip()
    if not text:
        return ""
    return get_registration_number_from_html(text).strip()


def export_remote_raw_text(raw_text: str, output_dir: Path, registration_number: str) -> Path:
    """将官网原始 HTML 写入目标目录（存在则覆盖）。

    Args:
        raw_text: 官网 HTML 原文。
        output_dir: 导出目录。
        registration_number: 备案号，用于生成文件名。

    Returns:
        写入后的文件路径。

    Raises:
        OSError: 目录创建或文件写入失败。
    """
    reg_no = (registration_number or "").strip()
    if not reg_no:
        raise ValueError("备案号为空，无法导出 HTML")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{reg_no}.html"
    output_path.write_text(raw_text, encoding="utf-8")
    return output_path
