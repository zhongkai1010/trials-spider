"""中英混合研究者名称清洗 task（业务逻辑待补充）."""

from __future__ import annotations

import logging
from typing import Any, Dict

from common.database import DatabaseConfig, SQLiteClient
from database.trials_investigator_names import update_trials_investigator_name_clean_name_by_id
from utils.name import remove_ascii_digits, remove_ascii_letters
from utils.types import WorkerConfig


def task(
    *,
    worker_config: WorkerConfig,
    rows: list[Dict[str, Any]],
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理 trials_investigator_names 多行（中英混合 category），并同步 clean_name 到数据库。

    Args:
        worker_config: worker 配置。
        rows: 行字典列表（SELECT * 结果）；当 clean_name 为 ``None`` 时直接跳过不更新。
            其余记录会先去掉英文字母、再去掉数字。
            若文本以半角/全角左括号开头，则取括号后内容并去掉尾部右括号；
            否则若包含左括号则保留左括号前半段，再去掉中间空格与首尾空格，最后写回数据库。
        logger: 日志器。

    Returns:
        含 processed、updated、skipped、error 的统计结果。
    """
    # region 步骤1: 初始化数据库连接
    db_cfg = DatabaseConfig(
        database_path=worker_config.database_path,
        create_if_not_exists=worker_config.create_if_not_exists,
        use_wal_mode=worker_config.use_wal_mode,
        busy_timeout_ms=worker_config.busy_timeout_ms,
        db_max_retries=worker_config.db_max_retries,
        db_retry_delay=worker_config.db_retry_delay,
    )
    db = SQLiteClient(worker_config.database_path, db_cfg)
    # endregion

    # region 步骤2: 循环处理 clean_name 并同步数据库
    processed = 0
    updated = 0
    skipped = 0
    error = 0

    try:
        for row in rows or []:
            processed += 1
            try:
                raw_id = row.get("id")
                if raw_id is None:
                    skipped += 1
                    continue
                row_id = int(raw_id)
                raw_clean_value = row.get("clean_name")
                if raw_clean_value is None:
                    skipped += 1
                    continue
                raw_clean = str(raw_clean_value).strip()

                # region 步骤2a: 去掉英文字母

                s = remove_ascii_letters(raw_clean)

                # endregion

                # region 步骤2b: 去掉数字

                s = remove_ascii_digits(s)

                # endregion

                # region 步骤2c: 括号特例处理与截断

                s = s.strip()
                if s.startswith("("):
                    s = s[1:].rstrip(")").strip()
                elif s.startswith("（"):
                    s = s[1:].rstrip("）").strip()
                else:
                    s = s.split("(", 1)[0]
                    s = s.split("（", 1)[0]
                clean_name = s.strip()

                # endregion

                # region 步骤2d: 去掉中间空格并再次去掉首尾空格

                clean_name = "".join(clean_name.split()).strip()

                # endregion

                ok = update_trials_investigator_name_clean_name_by_id(
                    db,
                    row_id=row_id,
                    clean_name=clean_name,
                )
                if ok:
                    updated += 1
                else:
                    skipped += 1
            except Exception as e:  # noqa: BLE001
                error += 1
                logger.error("  同步 clean_name 失败 id=%s: %s", row.get("id"), e, exc_info=True)
    except Exception as e:  # noqa: BLE001
        logger.error("  批量同步 clean_name 失败: %s", e, exc_info=True)
        error += max(len(rows or []) - processed, 0)
    finally:
        db.close()
    return {
        "processed": processed,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }
    # endregion
