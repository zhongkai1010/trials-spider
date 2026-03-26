"""中文机构分类任务处理模块。

子线程只解析 similarity 行、查预加载的 `standards_by_id`，在内存中产出:
- `name_operations`: 待同步到 `trials_institution_names` 的参数列表
- `alias_additions`: 待合并进 `trials_standard_institutions.aliases` 的增量

不写数据库；`run.py` 在线程结束后分步统一提交。
"""

from __future__ import annotations

import json
import logging
import threading
from collections import defaultdict
from typing import Optional, Set

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import update_names_by_clean_name_to_standard
from database.trials_standard_institutions import update_standard_aliases
from utils.aliases import normalize_aliases, parse_aliases_json
from utils.types import CNClassificationConfig


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    logger: logging.Logger,
    *,
    standards_by_id: dict[int, dict],
    rows: list[dict],
    position: int = 0,
    worker_name: str = "中文机构分类",
    pbar_lock: Optional[threading.Lock] = None,
) -> dict[str, object]:
    """处理指定区间的 similarity 匹配记录（仅组装数据）。

    Args:
        standards_by_id: `run.py` 预加载的 trials_standard_institutions 全表索引（只读，勿修改）。

    Returns:
        含 processed / skipped / error、name_operations、alias_additions 的字典。
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    stats: dict[str, int] = {"processed": 0, "skipped": 0, "error": 0}
    total = len(rows)
    pbar = create_tqdm(
        total=total,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="条",
        position=position,
        leave=True,
    )

    try:
        # region 1: 解析行，构建待处理列表与按 target_id 分组的 source_name
        work_items: list[tuple[str, int]] = []
        target_to_sources: dict[int, Set[str]] = defaultdict(set)
        for row in rows:
            stats["processed"] += 1
            source_name = str(row.get("source_name") or "").strip()
            target_id_raw = row.get("target_id")
            try:
                target_id = int(target_id_raw) if target_id_raw is not None else 0
            except Exception:
                target_id = 0

            if not source_name or target_id <= 0:
                stats["skipped"] += 1
            else:
                work_items.append((source_name, target_id))
                target_to_sources[target_id].add(source_name)

            with _lock:
                pbar.update(1)
        # endregion

        if not work_items:
            return {**stats, "name_operations": [], "alias_additions": {}}

        # region 2: 基于预加载标准表计算跳过集合与别名增量
        skipped_targets: Set[int] = set()
        target_std: dict[int, dict] = {}
        for target_id in sorted(target_to_sources.keys()):
            std = standards_by_id.get(target_id)
            if not std:
                skipped_targets.add(target_id)
                continue
            std_clean_name = str(std.get("clean_name") or "").strip()
            if not std_clean_name:
                skipped_targets.add(target_id)
                continue
            target_std[target_id] = std

        alias_additions: dict[int, set[str]] = defaultdict(set)
        for target_id in sorted(target_to_sources.keys()):
            if target_id in skipped_targets:
                continue
            std = target_std[target_id]
            aliases_list = parse_aliases_json(std.get("aliases"))
            aliases_norm = normalize_aliases(aliases_list)
            for sn in target_to_sources[target_id]:
                if sn not in aliases_norm:
                    alias_additions[target_id].add(sn)
        # endregion

        # region 3: 组装 trials_institution_names 同步操作（不写库）
        name_operations: list[dict[str, str]] = []
        for source_name, target_id in work_items:
            if target_id in skipped_targets:
                stats["skipped"] += 1
                continue
            std = target_std[target_id]
            name_operations.append(
                {
                    "old_clean_name": source_name,
                    "new_clean_name": str(std.get("clean_name") or "").strip(),
                    "country": str(std.get("country") or "").strip(),
                    "province": str(std.get("province") or "").strip(),
                    "city": str(std.get("city") or "").strip(),
                    "district": str(std.get("district") or "").strip(),
                    "address": str(std.get("address") or "").strip(),
                }
            )
        # endregion

    except Exception as e:
        logger.error(
            "CN_CLASSIFICATION 子线程组装数据失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
        return {**stats, "name_operations": [], "alias_additions": {}}
    finally:
        with _lock:
            pbar.close()

    return {
        **stats,
        "name_operations": name_operations,
        "alias_additions": dict(alias_additions),
    }


def task_apply_merged_aliases(
    cls_config: CNClassificationConfig,
    standards_by_id: dict[int, dict],
    merged_additions: dict[int, set[str]],
    logger: logging.Logger,
) -> int:
    """将合并后的别名增量写回 trials_standard_institutions（逐条提交 + 进度条）。

    Args:
        cls_config: CNClassificationConfig（用于提供 database_path 等 SQLiteClient 连接参数）
        standards_by_id: 预加载的快照（用于合并前的 aliases 基线）
        merged_additions: 按 standard id 合并后的待追加 source_name 集合
        logger: 日志

    Returns:
        0 表示成功，1 表示失败。
    """
    if not merged_additions:
        logger.info("  无待写回的 aliases 增量（全部已存在于预加载快照中或无新增）。")
        return 0

    db = SQLiteClient(cls_config.database_path, cls_config)
    err = 0
    pbar = create_tqdm(
        total=len(merged_additions),
        desc="标准表 aliases 回写",
        unit="条",
        position=0,
        leave=True,
    )
    try:
        for target_id in sorted(merged_additions.keys()):
            try:
                names_to_add = merged_additions[target_id]
                if not names_to_add:
                    continue
                std = standards_by_id.get(target_id)
                if not std:
                    logger.warning("  跳过 target_id=%s：预加载快照中不存在", target_id)
                    continue
                aliases_list = parse_aliases_json(std.get("aliases"))
                aliases_norm = normalize_aliases(aliases_list)
                merged = normalize_aliases(list(aliases_norm) + list(names_to_add))
                if merged == aliases_norm:
                    continue
                merged_sorted = sorted(merged, key=lambda x: (len(str(x)), str(x)))
                aliases_json_new = json.dumps(merged_sorted, ensure_ascii=False)
                update_standard_aliases(
                    db,
                    standard_id=target_id,
                    aliases_json=aliases_json_new,
                    auto_commit=True,
                )
            except Exception as e:
                err += 1
                logger.error(
                    "  aliases 回写失败: target_id=%s, error=%s",
                    target_id,
                    e,
                    exc_info=True,
                )
            finally:
                pbar.update(1)
    except Exception as e:
        logger.error("  统一回写 trials_standard_institutions.aliases 失败: %s", e, exc_info=True)
        return 1
    finally:
        try:
            pbar.close()
        except Exception:
            pass
        try:
            db.close()
        except Exception:
            pass
    return 1 if err > 0 else 0


def task_apply_merged_name_operations(
    cls_config: CNClassificationConfig,
    operations: list[dict[str, str]],
    logger: logging.Logger,
) -> tuple[int, int, int]:
    """将合并后的操作写回 trials_institution_names（逐条提交 + 进度条）。

    Args:
        cls_config: CNClassificationConfig（用于提供 database_path 等 SQLiteClient 连接参数）
        operations: 各线程组装的同步项（old_clean_name / new_clean_name / 地址字段）
        logger: 日志

    Returns:
        (受影响的 names 行数合计, 未命中行数的操作条数, 错误码 0|1)。
    """
    if not operations:
        logger.info("  无待同步的 trials_institution_names 操作。")
        return 0, 0, 0

    db = SQLiteClient(cls_config.database_path, cls_config)
    updated_sum = 0
    zero_hits = 0
    err = 0
    pbar = create_tqdm(
        total=len(operations),
        desc="names 回写",
        unit="条",
        position=0,
        leave=True,
    )
    try:
        for op in operations:
            old_clean_name = str(op.get("old_clean_name") or "").strip()
            try:
                n = update_names_by_clean_name_to_standard(
                    db,
                    old_clean_name=old_clean_name,
                    new_clean_name=str(op.get("new_clean_name") or "").strip(),
                    country=str(op.get("country") or "").strip(),
                    province=str(op.get("province") or "").strip(),
                    city=str(op.get("city") or "").strip(),
                    district=str(op.get("district") or "").strip(),
                    address=str(op.get("address") or "").strip(),
                    is_manual=1,
                    auto_commit=True,
                )
                if n > 0:
                    updated_sum += n
                else:
                    zero_hits += 1
            except Exception as e:
                err += 1
                logger.error(
                    "  names 回写失败: old_clean_name=%s, error=%s",
                    old_clean_name,
                    e,
                    exc_info=True,
                )
            finally:
                pbar.update(1)
    except Exception as e:
        logger.error("  统一更新 trials_institution_names 失败: %s", e, exc_info=True)
        return 0, 0, 1
    finally:
        try:
            pbar.close()
        except Exception:
            pass
        try:
            db.close()
        except Exception:
            pass
    return updated_sum, zero_hits, 1 if err > 0 else 0
