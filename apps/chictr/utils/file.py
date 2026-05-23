"""ChiCTR 文件工具：详情页文件名生成与保存、从文件名提取登记号。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from apps.chictr.constants import FILE_EXT_HTML
from common.file import sanitize_filename, validate_path_safety


def extract_registration_number(filename: str) -> Optional[str]:
    """从文件名中按 _ 分割提取登记号：取最后一段并去掉 .html。

    如 2014_12_03_ChiCTR-TTRCC-14005007.html -> ChiCTR-TTRCC-14005007，
    2026_01_06_ChiCTR2600116840.html -> ChiCTR2600116840。
    若最后一段不以 ChiCTR 开头则返回 None。
    """
    if not filename:
        return None
    parts = filename.strip().rsplit("_", 1)
    if len(parts) != 2:
        return None
    last = parts[1]
    if last.lower().endswith(".html"):
        last = last[:-5]
    if last.upper().startswith("CHICTR"):
        return last
    return None


def extract_history_version_date(filename: str) -> Optional[str]:
    """从历史版本文件名 ``YYYY_MM_DD_登记号.html`` 提取版本日期。

    Args:
        filename: 文件名（可含路径）。

    Returns:
        ``YYYY-MM-DD`` 格式日期；无法解析时返回 ``None``。
    """
    if not filename:
        return None
    name = Path(filename).name.strip()
    if name.lower().endswith(".html"):
        name = name[:-5]
    parts = name.split("_")
    if len(parts) < 4:
        return None
    y, m, d = parts[0], parts[1], parts[2]
    if not (len(y) == 4 and y.isdigit() and m.isdigit() and d.isdigit()):
        return None
    try:
        dt = datetime(int(y), int(m), int(d))
    except ValueError:
        return None
    result = dt.strftime("%Y-%m-%d")
    return result


def _format_registration_time_for_filename(
    registration_time: Optional[object],
) -> str:
    """将 registration_time 格式化为 YYYY_MM_DD，用于文件名。无效时返回 0000_00_00。"""
    if registration_time is None or registration_time == "":
        return "0000_00_00"
    raw = str(registration_time).strip()
    if not raw:
        return "0000_00_00"
    # 支持 2026-02-06、2026/02/06、20260206 等
    for sep in ("-", "/", "."):
        if sep in raw:
            parts = raw.split(sep)
            if len(parts) >= 3:
                try:
                    y, m, d = parts[0][:4], parts[1].zfill(2), parts[2][:2].zfill(2)
                    if len(parts[0]) >= 4 and parts[0][:4].isdigit():
                        return f"{y}_{m}_{d}"
                except (IndexError, ValueError):
                    pass
            break
    if len(raw) >= 8 and raw[:8].isdigit():
        return f"{raw[:4]}_{raw[4:6]}_{raw[6:8]}"
    return "0000_00_00"


def save_trial_detail_html(
    content: str,
    download_dir: Path,
    registration_number: str,
    registration_time: Optional[object],
) -> None:
    """将详情页 HTML 保存为 YYYY_MM_DD_登记号.html。

    内部使用 _format_registration_time_for_filename、sanitize_filename、validate_path_safety。
    不符合条件时抛出异常，由调用方 try/except 处理、写日志与计数。

    Args:
        content: HTML 内容。
        download_dir: 保存目录。
        registration_number: 登记号。
        registration_time: 注册时间（用于文件名日期部分）。

    Raises:
        ValueError: 文件名为空或路径不安全。
        OSError: 写入文件失败。
    """
    safe_number = (sanitize_filename(registration_number) or "").strip()
    if not safe_number:
        raise ValueError("文件名为空")
    date_part = _format_registration_time_for_filename(registration_time)
    filename = f"{date_part}_{safe_number}{FILE_EXT_HTML}"
    file_path = download_dir / filename
    ok, err = validate_path_safety(file_path, download_dir)
    if not ok:
        raise ValueError(err or "路径不安全")
    file_path.write_text(content, encoding="utf-8")


def save_change_detail_html(
    content: str,
    download_dir: Path,
    registration_number: str,
    version_time: Optional[object],
) -> None:
    """将历史版本详情页 HTML 保存为 YYYY_MM_DD_登记号.html。

    用于 change_download：version_time 如 2014-12-03，文件名如 2014_12_03_ChiCTR-TTRCC-14005007.html。

    Args:
        content: HTML 内容。
        download_dir: 保存目录。
        registration_number: 登记号。
        version_time: 版本时间（用于文件名日期部分，如 2014-12-03）。

    Raises:
        ValueError: 文件名为空或路径不安全。
        OSError: 写入文件失败。
    """
    safe_number = (sanitize_filename(registration_number) or "").strip()
    if not safe_number:
        raise ValueError("文件名为空")
    date_part = _format_registration_time_for_filename(version_time)
    filename = f"{date_part}_{safe_number}{FILE_EXT_HTML}"
    file_path = download_dir / filename
    ok, err = validate_path_safety(file_path, download_dir)
    if not ok:
        raise ValueError(err or "路径不安全")
    file_path.write_text(content, encoding="utf-8")
