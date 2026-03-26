"""读取 xlsx 并回写 trials_standard_institutions 表。

脚本执行流程：
1) 读取固定文件: `apps/scripts/institution/trials_standard_institutions_by_province.xlsx`
2) 遍历所有 Sheet 的数据行
3) 依据 `编号(id)` 回写 `trials_standard_institutions`
4) aliases 从单元格多行文本转换为 JSON 数组字符串后写入

说明：
- 不依赖 config.ini，不接收 CLI 参数。
- 仅按 id 更新现有记录；xlsx 中 id 为空或无效会跳过。
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from common.tqdm import create_tqdm


def _aliases_multiline_to_json(cell_value: Any) -> str:
    """把 xlsx 单元格中的多行别名文本转换为 JSON 数组字符串。"""
    if cell_value is None:
        return "[]"
    raw = str(cell_value).strip()
    if not raw:
        return "[]"
    parts = [x.strip() for x in raw.splitlines()]
    aliases = [x for x in parts if x]
    return json.dumps(aliases, ensure_ascii=False)


def _safe_int(v: Any) -> int:
    """安全转 int，失败返回 0。"""
    try:
        return int(v)
    except Exception:
        return 0


def main() -> None:
    """主流程：读取 xlsx 并回写数据库。"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    logger = logging.getLogger("import_standard_institutions_from_xlsx")

    # region 1: 路径准备
    repo_root = Path(__file__).resolve().parents[3]
    db_path = repo_root / "data" / "spider-trials.db"
    xlsx_path = Path(__file__).resolve().parent / "trials_standard_institutions_by_province.xlsx"
    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")
    if not xlsx_path.exists():
        raise FileNotFoundError(f"XLSX not found: {xlsx_path}")
    logger.info("DB path: %s", db_path)
    logger.info("XLSX path: %s", xlsx_path)
    # endregion

    # region 2: 读取 xlsx 并收集待更新记录
    wb = load_workbook(filename=str(xlsx_path), read_only=True, data_only=True)
    rows_to_update: list[tuple[str, str, str, str, str, str, str, str, int]] = []

    try:
        for ws in wb.worksheets:
            # 导出列约定：
            # A 编号, B 机构名称, C 机构简称, D 别名, E 国家, F 省份, G 城市, H 区县, I 详细地址
            for row in ws.iter_rows(min_row=2, values_only=True):
                record_id = _safe_int(row[0] if len(row) > 0 else None)
                if record_id <= 0:
                    continue

                name = str(row[1] or "").strip() if len(row) > 1 else ""
                clean_name = str(row[2] or "").strip() if len(row) > 2 else ""
                aliases_json = _aliases_multiline_to_json(row[3] if len(row) > 3 else "")
                country = str(row[4] or "").strip() if len(row) > 4 else ""
                province = str(row[5] or "").strip() if len(row) > 5 else ""
                city = str(row[6] or "").strip() if len(row) > 6 else ""
                district = str(row[7] or "").strip() if len(row) > 7 else ""
                address = str(row[8] or "").strip() if len(row) > 8 else ""

                rows_to_update.append(
                    (
                        name,
                        clean_name,
                        aliases_json,
                        country,
                        province,
                        city,
                        district,
                        address,
                        record_id,
                    )
                )
    finally:
        wb.close()
    # endregion

    # region 3: 回写数据库
    conn = sqlite3.connect(str(db_path))
    updated = 0
    skipped = 0
    try:
        cur = conn.cursor()
        pbar = create_tqdm(
            total=len(rows_to_update),
            desc="回写标准机构",
            unit="条",
            ncols=120,
            leave=True,
            position=0,
        )
        try:
            for item in rows_to_update:
                try:
                    cur.execute(
                        """
                        UPDATE trials_standard_institutions
                        SET
                            name = ?,
                            clean_name = ?,
                            aliases = ?,
                            country = ?,
                            province = ?,
                            city = ?,
                            district = ?,
                            address = ?,
                            updated_at = datetime('now')
                        WHERE id = ?
                        """,
                        item,
                    )
                    if cur.rowcount > 0:
                        updated += 1
                    else:
                        skipped += 1
                finally:
                    pbar.update(1)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            pbar.close()
    finally:
        conn.close()
    # endregion

    logger.info("Import finished. update_candidates=%d, updated=%d, skipped=%d", len(rows_to_update), updated, skipped)


if __name__ == "__main__":
    main()

