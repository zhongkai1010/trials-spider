"""标准机构 xlsx -> standard_rows（扩展条目）解析工具。

本模块仅负责把导出的 xlsx（按省份分 Sheet）解析为 `1_standard` pipeline 使用的
`standard_rows` 扩展条目列表（不写库）。
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from utils.aliases import normalize_aliases
from utils.utils import _norm_str_or_none, _safe_int


def _read_standard_institutions_by_province_xlsx(
    xlsx_path: Path,
    *,
    logger: logging.Logger | None = None,
) -> list[dict[str, Any]]:
    """从 `trials_standard_institution_by_province.xlsx` 读取所有行。

    约定列顺序（与导出脚本一致）：
    - A: id（编号）
    - B: name（机构名称）
    - C: clean_name（机构简称）
    - D: aliases（别名，多行文本）
    - E: country
    - F: province
    - G: city
    - H: district
    - I: address

    Returns:
        标准机构记录列表；每条记录包含：
        id/name/clean_name/aliases_multiline/country/province/city/district/address
    """
    if logger:
        logger.info("  读取标准机构 xlsx: {}", xlsx_path)

    wb = load_workbook(filename=str(xlsx_path), read_only=True, data_only=True)
    try:
        items: list[dict[str, Any]] = []
        for ws in wb.worksheets:
            for row in ws.iter_rows(min_row=2, values_only=True):
                if not row:
                    continue

                record_id_int = _safe_int(row[0])
                if record_id_int <= 0:
                    continue

                name = str(row[1] or "").strip() if len(row) > 1 else ""
                clean_name = str(row[2] or "").strip() if len(row) > 2 else ""
                aliases_multiline = str(row[3] or "").strip() if len(row) > 3 else ""
                country = str(row[4] or "").strip() if len(row) > 4 else ""
                province = str(row[5] or "").strip() if len(row) > 5 else ""
                city = str(row[6] or "").strip() if len(row) > 6 else ""
                district = str(row[7] or "").strip() if len(row) > 7 else ""
                address = str(row[8] or "").strip() if len(row) > 8 else ""

                items.append(
                    {
                        "id": record_id_int,
                        "name": name,
                        "clean_name": clean_name,
                        "aliases_multiline": aliases_multiline,
                        "country": country,
                        "province": province,
                        "city": city,
                        "district": district,
                        "address": address,
                    }
                )

        if logger:
            logger.info("  xlsx 读取完成: total={}", len(items))
        return items
    finally:
        wb.close()


def parse_standard_rows_from_xlsx(
    xlsx_path: Path,
    *,
    logger: logging.Logger | None = None,
) -> tuple[list[dict], int]:
    """从标准机构 xlsx 解析出 `standard_rows` 扩展条目列表。

    输出结构与 `apps/institution/workers/1_standard/task.py` 中定义一致：
    {
      name, clean_name, raw_clean_name,
      country, province, city, district, address
    }

    规则：
    - aliases_multiline 拆分为多条 raw_clean_name
    - 始终保证 clean_name 也作为 raw_clean_name 出现
    - 以 (name, raw_clean_name) 去重（后者覆盖前者）

    Returns:
        (standard_rows, error_code)；error_code 为 0/1
    """
    # region 步骤1: 读取 xlsx；缺失/损坏时降级为空列表（不中断主流程）
    try:
        items = _read_standard_institutions_by_province_xlsx(xlsx_path, logger=logger)
    except FileNotFoundError:
        if logger:
            logger.warning("  标准机构 xlsx 不存在，按空数据继续: {}", xlsx_path)
        return [], 0
    except (zipfile.BadZipFile, KeyError) as e:
        if logger:
            logger.warning("  标准机构 xlsx 非法或已损坏（将按空数据继续）: {}", e)
        return [], 0
    except Exception as e:  # noqa: BLE001
        if logger:
            logger.exception(
                "  读取标准机构 xlsx 失败: {}",
                e,
            )
        return [], 1
    # endregion

    # region 步骤2: 扩展 aliases 并去重生成 standard_rows
    by_key: dict[tuple[str, str], dict] = {}
    for it in items:
        name = str(it.get("name") or "").strip()
        clean_name = str(it.get("clean_name") or "").strip()
        if not name or not clean_name:
            continue

        aliases_multiline = str(it.get("aliases_multiline") or "").strip()
        aliases: list[str] = []
        if aliases_multiline:
            for line in aliases_multiline.splitlines():
                v = str(line or "").strip()
                if v:
                    aliases.append(v)

        aliases = normalize_aliases(aliases + [clean_name])

        country = _norm_str_or_none(it.get("country"))
        province = _norm_str_or_none(it.get("province"))
        city = _norm_str_or_none(it.get("city"))
        district = _norm_str_or_none(it.get("district"))
        address = _norm_str_or_none(it.get("address"))

        for raw in aliases:
            raw_clean_name = str(raw or "").strip()
            if not raw_clean_name:
                continue
            by_key[(name, raw_clean_name)] = {
                "name": name,
                "clean_name": clean_name,
                "raw_clean_name": raw_clean_name,
                "country": country,
                "province": province,
                "city": city,
                "district": district,
                "address": address,
            }

    rows = list(by_key.values())
    if logger:
        logger.info("  xlsx 扩展条目数: {}（去重后）", len(rows))
        logger.info("-" * 60)
    return rows, 0
    # endregion
