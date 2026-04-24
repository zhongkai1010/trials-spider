"""纯中文研究者名称清洗 task：按切片规范化并写库。"""

from __future__ import annotations

import logging
from typing import Any, Dict, NamedTuple, Optional

from common.database import DatabaseConfig, SQLiteClient
from database.trials_investigator_names import (
    delete_trials_investigator_name_by_id,
    update_trials_investigator_name_clean_name_by_id,
    upsert_trials_investigator_name,
)
from utils.name import (
    collapse_whitespace,
    fullwidth_to_halfwidth,
    remove_space_between_single_cn_chars,
    remove_trial_institution_terms,
    strip_clean_name_special_symbols,
)
from utils.types import WorkerConfig


def task_clean_name(
    *,
    worker_config: WorkerConfig,
    rows: list[Dict[str, Any]],
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """并发任务：按切片对 clean_name 去噪并写回数据库。

    Args:
        worker_config: worker 配置。
        rows: 原始行列表。
        start: 切片起始下标（含）。
        end: 切片结束下标（含）。
        logger: 日志器。
        pbar: 可选进度条；每处理一行更新一次。

    Returns:
        含 total、updated、skipped、error 的统计结果。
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

    # region 步骤2: 按切片规范化并写库

    total = 0
    updated = 0
    skipped = 0
    error = 0
    safe_start = max(0, int(start))
    safe_end = min(int(end), len(rows or []) - 1)
    if safe_end < safe_start:
        db.close()
        return {"total": 0, "updated": 0, "skipped": 0, "error": 0}

    try:
        for idx in range(safe_start, safe_end + 1):
            total += 1
            if pbar is not None:
                pbar.update(1)
            row = rows[idx]
            item = dict(row)
            try:
                raw_id = item.get("id")
                if raw_id is None:
                    skipped += 1
                    continue
                row_id = int(raw_id)
                raw_clean = str(item.get("clean_name") or "").strip()
                raw_name = str(item.get("name") or "").strip()
                source = raw_clean if raw_clean else raw_name
                # 1. 全角转半角
                s = fullwidth_to_halfwidth(source)
                # 2. 合并空白
                s = collapse_whitespace(s)
                # 3. 仅一个空格且两侧是单个中文字符时去掉空格
                s = remove_space_between_single_cn_chars(s)
                # 4. 移除临床试验机构等噪声词
                s = remove_trial_institution_terms(s)
                # 5. 统一分号后空格（"; " -> ";"）
                s = s.replace("; ", ";")
                # 6. 含逗号时仅取前半段
                s = s.split(",", 1)[0]
                s = s.split("，", 1)[0]
                # 7. 去除首尾分号（半角/全角）
                s = s.strip(";；")
                # 8. 再次合并空白后写库
                s = collapse_whitespace(s)
                # 7. 去除首尾分隔符（半角/全角）
                s = s.strip("/\\")

                ok = update_trials_investigator_name_clean_name_by_id(
                    db,
                    row_id=row_id,
                    clean_name=s,
                )
                if ok:
                    updated += 1
                else:
                    skipped += 1
            except Exception as e:  # noqa: BLE001
                error += 1
                logger.error("  规范化 clean_name 失败 id=%s: %s", item.get("id"), e, exc_info=True)
    except Exception as e:  # noqa: BLE001
        logger.error("  批量规范化 clean_name 失败: %s", e, exc_info=True)
        error += max((safe_end - safe_start + 1) - total, 0)
    finally:
        db.close()

    # endregion

    return {"total": total, "updated": updated, "skipped": skipped, "error": error}


def task_strip_clean_name_special_symbols(
    *,
    worker_config: WorkerConfig,
    rows: list[Dict[str, Any]],
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """并发任务：去掉 clean_name 中杂符号并写回数据库（仅 is_manual=0）。

    Args:
        worker_config: worker 配置。
        rows: 原始行列表。
        start: 切片起始下标（含）。
        end: 切片结束下标（含）。
        logger: 日志器。
        pbar: 可选进度条；每处理一行更新一次。

    Returns:
        含 total、updated、skipped、error 的统计结果。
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

    # region 步骤2: 去杂符号并写库

    total = 0
    updated = 0
    skipped = 0
    error = 0
    safe_start = max(0, int(start))
    safe_end = min(int(end), len(rows or []) - 1)
    if safe_end < safe_start:
        db.close()
        return {"total": 0, "updated": 0, "skipped": 0, "error": 0}

    try:
        for idx in range(safe_start, safe_end + 1):
            total += 1
            if pbar is not None:
                pbar.update(1)
            row = rows[idx]
            item = dict(row)
            try:
                raw_id = item.get("id")
                if raw_id is None:
                    skipped += 1
                    continue
                row_id = int(raw_id)
                raw_clean = str(item.get("clean_name") or "").strip()
                if not raw_clean:
                    skipped += 1
                    continue
                s = strip_clean_name_special_symbols(raw_clean)
                s = collapse_whitespace(s)
                if s == raw_clean:
                    skipped += 1
                    continue
                ok = update_trials_investigator_name_clean_name_by_id(
                    db,
                    row_id=row_id,
                    clean_name=s,
                )
                if ok:
                    updated += 1
                else:
                    skipped += 1
            except Exception as e:  # noqa: BLE001
                error += 1
                logger.error("  清除 clean_name 杂符号失败 id=%s: %s", item.get("id"), e, exc_info=True)
    except Exception as e:  # noqa: BLE001
        logger.error("  批量清除 clean_name 杂符号失败: %s", e, exc_info=True)
        error += max((safe_end - safe_start + 1) - total, 0)
    finally:
        db.close()

    # endregion

    return {"total": total, "updated": updated, "skipped": skipped, "error": error}


class CleanNameSplitSpec(NamedTuple):
    """单轮 clean_name 拆分配置（字段语义与 ``task_split_clean_name`` 一致）。

    Attributes:
        separator: 归一化后用于 ``split`` 的半角分隔符。
        separator_aliases: 需先替换为 ``separator`` 的别名（如全角符号）。
        log_label: 日志中的分隔符名称（简体中文）。
    """

    separator: str
    separator_aliases: tuple[str, ...]
    log_label: str


# 纯中文清洗：多轮拆分顺序。增删或改顺序只改此元组；run 每轮拉库后并发调用 task_split_clean_name。
CN_PURE_CLEAN_NAME_SPLIT_SPECS: tuple[CleanNameSplitSpec, ...] = (
    CleanNameSplitSpec("/", ("／",), "斜杠"),
    CleanNameSplitSpec(";", ("；",), "分号"),
    CleanNameSplitSpec("&", ("＆",), "与符"),
    CleanNameSplitSpec("、", ("、",), "顿号"),
    CleanNameSplitSpec(" ", (" ",), "空格"),
    CleanNameSplitSpec("\\", ("＼",), "反斜杠"),
)


def task_split_clean_name(
    *,
    worker_config: WorkerConfig,
    rows: list[Dict[str, Any]],
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
    separator: str,
    separator_aliases: Optional[list[str]] = None,
    log_label: str = "分隔符",
) -> Dict[str, int]:
    """并发任务：按指定分隔符拆分 clean_name，upsert 新记录并删除原记录。

    多分隔符场景下由 ``CN_PURE_CLEAN_NAME_SPLIT_SPECS`` 描述各轮配置，
    ``run.py`` 对每条配置分别拉取数据并提交本任务。
    """
    db_cfg = DatabaseConfig(
        database_path=worker_config.database_path,
        create_if_not_exists=worker_config.create_if_not_exists,
        use_wal_mode=worker_config.use_wal_mode,
        busy_timeout_ms=worker_config.busy_timeout_ms,
        db_max_retries=worker_config.db_max_retries,
        db_retry_delay=worker_config.db_retry_delay,
    )
    db = SQLiteClient(worker_config.database_path, db_cfg)

    total = 0
    updated = 0
    skipped = 0
    error = 0
    safe_start = max(0, int(start))
    safe_end = min(int(end), len(rows or []) - 1)
    if safe_end < safe_start:
        db.close()
        return {"total": 0, "updated": 0, "skipped": 0, "error": 0}

    try:
        for idx in range(safe_start, safe_end + 1):
            total += 1
            if pbar is not None:
                pbar.update(1)
            row = dict(rows[idx])
            try:
                raw_id = row.get("id")
                if raw_id is None:
                    skipped += 1
                    continue
                row_id = int(raw_id)
                clean_name = str(row.get("clean_name") or "").strip()
                normalized_clean_name = clean_name
                for alias in separator_aliases or []:
                    normalized_clean_name = normalized_clean_name.replace(alias, separator)
                if separator not in normalized_clean_name:
                    skipped += 1
                    continue

                segments = [part.strip() for part in normalized_clean_name.split(separator) if part.strip()]
                # 例如 "丁艳华;"：过滤空片段后只剩 1 条，不执行拆分。
                if len(segments) <= 1:
                    skipped += 1
                    continue

                source = str(row.get("source") or "").strip()
                third_party_id = str(row.get("third_party_id") or "").strip()
                if not source or not third_party_id:
                    skipped += 1
                    continue

                inserted_or_updated = 0
                for part in segments:
                    part_name = part.strip()
                    if not part_name:
                        continue
                    result = upsert_trials_investigator_name(
                        db,
                        name=part_name,
                        source=source,
                        third_party_id=third_party_id,
                        institution_name=str(row.get("institution_name") or "").strip() or None,
                        clean_name=part_name,
                        institution_clean_name=str(row.get("institution_clean_name") or "").strip() or None,
                        degree=str(row.get("degree") or "").strip() or None,
                        title=str(row.get("title") or "").strip() or None,
                        phone=str(row.get("phone") or "").strip() or None,
                        email=str(row.get("email") or "").strip() or None,
                        specialty_name=str(row.get("specialty_name") or "").strip() or None,
                        category=str(row.get("category") or "").strip() or None,
                        country=str(row.get("country") or "").strip() or None,
                        province=str(row.get("province") or "").strip() or None,
                        city=str(row.get("city") or "").strip() or None,
                        district=str(row.get("district") or "").strip() or None,
                        address=str(row.get("address") or "").strip() or None,
                        is_manual=int(row.get("is_manual") or 0),
                    )
                    if result in ("inserted", "updated"):
                        inserted_or_updated += 1
                if inserted_or_updated == 0:
                    skipped += 1
                    continue

                deleted = delete_trials_investigator_name_by_id(db, row_id=row_id)
                if deleted:
                    updated += 1
                else:
                    skipped += 1
            except Exception as e:  # noqa: BLE001
                error += 1
                logger.error("  %s拆分处理失败 id=%s: %s", log_label, row.get("id"), e, exc_info=True)
    except Exception as e:  # noqa: BLE001
        logger.error("  批量%s拆分处理失败: %s", log_label, e, exc_info=True)
        error += max((safe_end - safe_start + 1) - total, 0)
    finally:
        db.close()

    return {"total": total, "updated": updated, "skipped": skipped, "error": error}
