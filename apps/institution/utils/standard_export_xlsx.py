"""标准机构数据导出到 xlsx（按省份分 Sheet）。"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from database import session_scope
from database.repositories.trials_standard_institution import TrialsStandardInstitutionRepository
from database.types import DatabaseConfig


def _normalize_sheet_title(raw_title: str, used_titles: set[str]) -> str:
    """规范化 Excel Sheet 名称，并处理重名。"""
    title = (raw_title or "").strip()
    if not title:
        title = "未填写省份"
    title = re.sub(r"[\\/*?:\[\]]", "_", title)
    title = title[:31] if len(title) > 31 else title
    if not title:
        title = "Sheet"

    if title not in used_titles:
        used_titles.add(title)
        return title

    i = 2
    while True:
        suffix = f"_{i}"
        max_len = 31 - len(suffix)
        base = title[:max_len] if max_len > 0 else "S"
        candidate = f"{base}{suffix}"
        if candidate not in used_titles:
            used_titles.add(candidate)
            return candidate
        i += 1


def _aliases_to_multiline_text(aliases_raw: Any) -> str:
    """将 trials_standard_institution.aliases(JSON 数组字符串)转换为多行文本。"""
    if aliases_raw is None:
        return ""
    raw = str(aliases_raw).strip()
    if not raw:
        return ""
    try:
        parsed = json.loads(raw)
    except Exception:
        return raw
    if not isinstance(parsed, list):
        return raw

    vals: list[str] = []
    for x in parsed:
        if not isinstance(x, str):
            continue
        v = x.strip()
        if not v:
            continue
        vals.append(v)
    return "\n".join(vals)


def _apply_sheet_styles(ws: Any, header_count: int, data_row_count: int) -> None:
    """应用表头底色、边框、对齐、列宽和默认行高。"""
    header_fill = PatternFill(fill_type="solid", fgColor="D9E1F2")
    header_font = Font(bold=True, color="000000")
    border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    # 标题行样式
    for col_idx in range(1, header_count + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # 数据行样式
    max_row = 1 + data_row_count
    for r in range(1, max_row + 1):
        for col_idx in range(1, header_count + 1):
            c = ws.cell(row=r, column=col_idx)

            # 有值才加边框；且别名列（第 4 列）不加边框
            if col_idx != 4 and c.value is not None and str(c.value).strip() != "":
                c.border = border

            if r > 1:
                if col_idx == 4:
                    c.alignment = Alignment(vertical="top", wrap_text=True)
                elif col_idx in (5, 6, 7, 8):
                    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=False)
                else:
                    c.alignment = Alignment(vertical="center", wrap_text=False)

    # 固定列宽
    fixed_widths = {
        1: 10,  # 编号
        2: 36,  # 机构名称
        3: 28,  # 机构简称
        4: 48,  # 别名（多行）
        5: 12,  # 国家
        6: 14,  # 省份
        7: 14,  # 城市
        8: 14,  # 区县
        9: 40,  # 详细地址
    }
    for col_idx, width in fixed_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # 默认行高
    ws.sheet_format.defaultRowHeight = 20


def export_standard_institutions_by_province_xlsx(
    *,
    database_path: str,
    output_path: Path,
) -> None:
    """将 `trials_standard_institution` 导出为“按 province 分 Sheet”的 xlsx。

    Args:
        database_path: SQLite 数据库路径。
        output_path: 输出 xlsx 文件路径。
    """
    with session_scope(DatabaseConfig(database_path=database_path)) as session:
        rows = TrialsStandardInstitutionRepository(session).fetch_all()
    export_headers = [
        "编号",
        "机构名称",
        "机构简称",
        "别名",
        "国家",
        "省份",
        "城市",
        "区县",
        "详细地址",
    ]

    # region 1: 读取与分组
    standards = rows or []
    grouped_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in standards:
        province = str(r.get("province") or "").strip()
        grouped_rows[province].append(r)
    # endregion

    # region 2: 写入 xlsx
    wb = Workbook()
    if wb.worksheets:
        wb.remove(wb.worksheets[0])

    used_titles: set[str] = set()
    # 按记录数降序；同数量时按省名降序。
    group_items = sorted(
        grouped_rows.items(),
        key=lambda kv: (len(kv[1]), kv[0]),
        reverse=True,
    )

    for province, rows in group_items:
        province_label = province if province else "未填写省份"
        raw_title = f"{province_label}({len(rows)})"
        sheet_title = _normalize_sheet_title(raw_title, used_titles)
        ws = wb.create_sheet(title=sheet_title)

        # 表头
        ws.append(export_headers)

        # 数据行（按 name 排序）
        sorted_rows = sorted(rows, key=lambda r: str(r.get("name") or "").strip())
        for record in sorted_rows:
            ws.append(
                [
                    record.get("id"),
                    record.get("name"),
                    record.get("clean_name"),
                    _aliases_to_multiline_text(record.get("aliases")),
                    record.get("country"),
                    record.get("province"),
                    record.get("city"),
                    record.get("district"),
                    record.get("address"),
                ]
            )

        _apply_sheet_styles(ws, header_count=len(export_headers), data_row_count=len(rows))
    # endregion

    wb.save(str(output_path))
    # endregion
