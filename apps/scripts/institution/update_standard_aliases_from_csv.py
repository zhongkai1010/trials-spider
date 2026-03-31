"""根据 names.csv 更新 trials_standard_institutions.aliases 字段。

names.csv 约定：
- 共 2 列：
  - 第 1 列：医院别名 alias
  - 第 2 列：医院名称/已存在的别名，用于在 trials_standard_institutions.aliases 中匹配记录

处理规则：
- 逐行读取 CSV：
  - 若任一列为空，跳过
  - 使用第 2 列的值调用 get_standard_by_alias，在 aliases 字段中模糊匹配标准机构记录
  - 若未匹配到记录，跳过
  - 解析该记录当前的 aliases(JSON 数组)：
    - 若第 1 列别名已存在于数组中，跳过
    - 否则将第 1 列别名追加到数组中，并通过 update_standard_aliases 回写

注意：
- trials_standard_institutions.aliases 按约定存放 JSON 字符串数组，例如：["北京协和医院","协和医院"]。
- JSON 的解析与合并在本脚本中完成，update_standard_aliases 只负责写回字符串。
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Dict

from apps.institution.database.trials_standard_institutions import (
    get_standard_by_alias,
    update_standard_aliases,
)
from common.database import DatabaseConfig, SQLiteClient


def setup_logger() -> logging.Logger:
    """创建简单的控制台日志 logger。"""
    logger = logging.getLogger("update_standard_aliases_from_csv")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


def parse_aliases_json_safe(aliases_raw: object, logger: logging.Logger) -> list[str]:
    """将 aliases 原始字段解析为 list[str]，解析失败时返回空列表。"""
    if aliases_raw is None:
        return []
    raw_str = str(aliases_raw).strip()
    if not raw_str:
        return []
    try:
        parsed = json.loads(raw_str)
    except Exception as e:  # noqa: BLE001
        logger.warning("aliases JSON 解析失败，跳过本条记录: %s", e)
        return []
    if not isinstance(parsed, list):
        return []
    result: list[str] = []
    for item in parsed:
        if isinstance(item, str):
            s = item.strip()
            if s:
                result.append(s)
    return result


def update_aliases_from_csv(
    csv_path: Path,
    db: SQLiteClient,
    logger: logging.Logger,
) -> Dict[str, int]:
    """从 CSV 读取别名映射并更新 trials_standard_institutions.aliases。

    Args:
        csv_path: names.csv 文件路径
        db: 已初始化好的 SQLiteClient 实例
        logger: 日志记录器

    Returns:
        统计信息字典，包含 processed / updated / skipped / error 数量。
    """
    stats: Dict[str, int] = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}

    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV 文件不存在: {csv_path}")

    # names.csv 为本地 Windows 环境导出文件，编码为 GBK
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        for row_idx, row in enumerate(reader, start=1):
            try:
                # 兼容空行或列数不足的情况
                if not row or len(row) < 2:
                    stats["skipped"] += 1
                    continue

                alias = (row[0] or "").strip()
                standard_key = (row[1] or "").strip()
                if not alias or not standard_key:
                    stats["skipped"] += 1
                    continue

                # 使用第 2 列的值在 aliases 中模糊匹配标准记录
                record = get_standard_by_alias(db, alias=standard_key)
                if not record:
                    stats["skipped"] += 1
                    continue

                standard_id = int(record["id"])
                current_aliases = parse_aliases_json_safe(record.get("aliases"), logger)

                # 若别名已存在于数组中，跳过
                if alias in current_aliases:
                    stats["skipped"] += 1
                    continue

                current_aliases.append(alias)
                aliases_json = json.dumps(current_aliases, ensure_ascii=False)
                update_standard_aliases(
                    db,
                    standard_id=standard_id,
                    aliases_json=aliases_json,
                )
                stats["updated"] += 1
            except Exception as e:  # noqa: BLE001
                stats["error"] += 1
                logger.error(
                    "处理 CSV 第 %d 行失败: row=%r, error=%s",
                    row_idx,
                    row,
                    e,
                    exc_info=True,
                )
            finally:
                stats["processed"] += 1

    return stats


def main() -> None:
    """脚本入口：读取 names.csv 并更新标准机构表 aliases。"""
    logger = setup_logger()
    # 当前文件路径示例：
    # D:\projects\trials-spider\apps\script\institution\update_standard_aliases_from_csv.py
    # parents[0] = institution, parents[1] = script, parents[2] = apps, parents[3] = trials-spider(项目根目录)
    project_root = Path(__file__).resolve().parents[3]

    # 数据库文件路径固定为 data/trials-spider.db（相对于项目根目录）
    db_path = project_root / "data" / "trials-spider.db"
    db_config = DatabaseConfig(
        database_path=str(db_path),
        create_if_not_exists=False,
        use_wal_mode=True,
    )

    db = SQLiteClient(db_path, db_config)

    try:
        csv_path = project_root / "apps" / "scripts" / "institution" / "names.csv"
        stats = update_aliases_from_csv(csv_path, db, logger)
        logger.info(
            "处理完成: processed=%d, updated=%d, skipped=%d, error=%d",
            stats["processed"],
            stats["updated"],
            stats["skipped"],
            stats["error"],
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
