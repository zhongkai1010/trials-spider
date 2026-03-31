"""按 province 分 Sheet 导出 trials_standard_institutions 到 xlsx。

脚本执行流程：
1) 连接固定数据库: `data/trials-spider.db`
2) 读取 `trials_standard_institutions` 全量数据
3) 以 `province` 分组，每个省份生成一个 Sheet
4) 每个 Sheet 写入同样的表头与对应分组数据
5) 输出到 `apps/scripts/institution/trials_standard_institutions_by_province.xlsx`

说明：
- 不依赖 config.ini，不接收 CLI 参数。
- province 为空时，归入 `未填写省份` Sheet。
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def _normalize_sheet_title(raw_title: str, used_titles: set[str]) -> str:
    """规范化 Excel Sheet 名称，并处理重名。

    Args:
        raw_title: 原始名称（通常是 province）
        used_titles: 已使用的 sheet 名集合（用于去重）

    Returns:
        可用于 openpyxl 的唯一 sheet 名。
    """
    # region 1: 基础清理（去空、替换非法字符、截断长度）
    title = (raw_title or "").strip()
    if not title:
        title = "未填写省份"
    title = re.sub(r"[\\/*?:\[\]]", "_", title)
    title = title[:31] if len(title) > 31 else title
    if not title:
        title = "Sheet"
    # endregion

    # region 2: 处理同名冲突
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
    # endregion


def _fetch_table_columns(cursor: sqlite3.Cursor, table_name: str) -> list[str]:
    """读取目标表字段名（按建表顺序）。"""
    cursor.execute(f"PRAGMA table_info({table_name})")
    rows = cursor.fetchall()
    return [str(r[1]) for r in rows]


def _fetch_grouped_rows(cursor: sqlite3.Cursor, table_name: str, columns: list[str]) -> dict[str, list[dict[str, Any]]]:
    """查询并按 province 分组返回全量记录。"""
    cols_sql = ", ".join(columns)
    cursor.execute(
        f"""
        SELECT {cols_sql}
        FROM {table_name}
        ORDER BY
            TRIM(COALESCE(province, '')),
            TRIM(COALESCE(city, '')),
            id
        """
    )
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in cursor.fetchall():
        record = dict(row)
        province = str(record.get("province") or "").strip()
        grouped[province].append(record)
    return grouped


def _aliases_to_multiline_text(aliases_raw: Any) -> str:
    """将 aliases JSON 数组转换为多行文本（每个别名一行）。"""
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
    """应用表头底色、边框和固定列宽样式。"""
    # region 1: 定义样式
    header_fill = PatternFill(fill_type="solid", fgColor="D9E1F2")
    header_font = Font(bold=True, color="000000")
    border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )
    # endregion

    # region 2: 标题行样式
    for col_idx in range(1, header_count + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    # endregion

    # region 3: 有值单元格边框 + 数据行对齐
    max_row = 1 + data_row_count
    for r in range(1, max_row + 1):
        for col_idx in range(1, header_count + 1):
            c = ws.cell(row=r, column=col_idx)
            if col_idx != 4 and c.value is not None and str(c.value).strip() != "":
                c.border = border
            if r > 1:
                if col_idx == 4:
                    c.alignment = Alignment(vertical="top", wrap_text=True)
                elif col_idx in (5, 6, 7, 8):
                    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=False)
                else:
                    c.alignment = Alignment(vertical="center", wrap_text=False)
    # endregion

    # region 4: 固定列宽（可手动调整）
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
    # endregion

    # region 5: 默认行高（可手动调整）
    ws.sheet_format.defaultRowHeight = 20
    # endregion


def main() -> None:
    """主流程：读取 DB 并导出按省份分 Sheet 的 xlsx。"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger = logging.getLogger("export_standard_institutions_by_province_xlsx")

    # region 1: 路径与连接准备
    repo_root = Path(__file__).resolve().parents[3]
    db_path = repo_root / "data" / "trials-spider.db"
    output_path = Path(__file__).resolve().parent / "trials_standard_institutions_by_province.xlsx"
    table_name = "trials_standard_institutions"

    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")
    logger.info("DB path: %s", db_path)
    logger.info("Output path: %s", output_path)
    # endregion

    # region 2: 查询数据并按 province 分组
    conn = sqlite3.connect(str(db_path))
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        columns = _fetch_table_columns(cursor, table_name)
        if not columns:
            raise RuntimeError(f"Table not found or no columns: {table_name}")

        grouped_rows = _fetch_grouped_rows(cursor, table_name, columns)
    finally:
        conn.close()
    # endregion

    # region 3: 写入 xlsx（按 province 分 Sheet）
    wb = Workbook()
    if wb.worksheets:
        wb.remove(wb.worksheets[0])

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

    wb.save(str(output_path))
    logger.info("Export finished. sheet_count=%d, row_groups=%d", len(wb.sheetnames), len(group_items))
    # endregion


if __name__ == "__main__":
    main()
