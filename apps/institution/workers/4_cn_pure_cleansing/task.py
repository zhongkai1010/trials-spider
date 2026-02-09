"""CN_PURE clean_name 后处理任务模块。

提供任务处理函数，供 run.py 按任务范围调用。
处理逻辑：
- 缺字修复：文本不含"学院"但含"院"时，在"院"前补"医"
- 按分隔符分割取首段并保留分隔符
- 解析地址提取省市区
- 将处理结果回写到 trials_institution_names
"""

import logging
import threading
from typing import Any, Dict, List, Optional

from apps.institution.utils.config import CleansingConfig
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_cn_pure_names import (
    fetch_cn_pure_names_range,
    update_cn_pure_name_clean_name_and_location,
)
from utils.utils import parse_address_for_site

# 默认分隔符列表
DEFAULT_SEPARATORS: List[str] = [" ", "医院", "中心", "学院", "醫院"]


def _fix_missing_medical_char_before_yuan(text: str) -> str:
    """缺字修复：文本不含"学院"但含"院"时，在"院"前补"医"。

    规则：
    - 当文本包含"学院"时不处理（如"医学院""护理学院"）
    - 当文本中完全不包含"医"，但出现"院"时，将"院"补成"医院"
    """
    if not text:
        return ""
    if "学院" in text:
        return text
    if "院" not in text:
        return text
    if "医" in text:
        return text
    return text.replace("院", "医院")


def _process_clean_name_by_separators(
    clean_name: str,
    separators: List[str],
) -> str:
    """按分隔符处理 clean_name：依次分割取首段并保留分隔符。"""
    new_clean_name = clean_name or ""

    # 如果文字中间有"号"，就按"号"进行分割，取第2个元素
    if new_clean_name and "号" in new_clean_name:
        parts = new_clean_name.split("号")
        if len(parts) >= 2:
            second_part = (parts[1] or "").strip()
            if second_part:
                new_clean_name = second_part

    # 遍历分隔符数组，依次分割取第一个，并保留分隔符
    for separator in separators:
        if not new_clean_name or separator not in new_clean_name:
            continue
        # 特殊情况：如果"医院"和"中心"同时存在，就不按"中心"分割
        if separator == "中心" and "医院" in new_clean_name:
            continue
        # 特殊情况：如果"医院"和"学院"同时存在，就不按"学院"分割
        if separator == "学院" and "医院" in new_clean_name:
            continue

        parts = new_clean_name.split(separator, 1)
        new_clean_name = parts[0] + separator

        # 特殊处理：如果分隔符是"医院"且后面紧跟着")"，则一起保留
        if separator == "医院" and len(parts) > 1:
            remaining = parts[1] or ""
            if remaining.startswith(")"):
                new_clean_name += ")"

    # 最后处理：去除名称中的所有空格
    if new_clean_name:
        new_clean_name = new_clean_name.replace(" ", "")

    return new_clean_name


def _parse_location_from_row(
    row: Dict[str, Any],
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """根据行数据解析省市区。

    规则：
    - 若 address 有值：直接用 address 解析
    - 若 address 无值：使用 province/city/district 拼接后解析
    """
    address = str(row.get("address") or "").strip()
    if address:
        return parse_address_for_site(address)

    province = str(row.get("province") or "").strip()
    city = str(row.get("city") or "").strip()
    district = str(row.get("district") or "").strip()

    merged = "".join([part for part in (province, city, district) if part])
    if not merged:
        return None, None, None

    return parse_address_for_site(merged)


def _process_cn_pure_row(
    logger: logging.Logger,
    db_client: SQLiteClient,
    row: Dict[str, Any],
    separators: List[str],
) -> Dict[str, int]:
    """处理单行 trials_institution_names(category=cn_pure) 数据，返回处理统计。"""
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    try:
        record_id_raw = row.get("id")
        if record_id_raw is None:
            raise ValueError("记录缺少 id 字段")
        record_id = int(record_id_raw)

        is_manual = row.get("is_manual", 0)
        old_clean_name = str(row.get("clean_name") or "")
        if not old_clean_name.strip():
            stats["skipped"] += 1
            stats["processed"] += 1
            return stats

        # is_manual=1 时不修改 clean_name，只解析地址
        if is_manual == 1:
            new_clean_name = old_clean_name
        else:
            # 缺字修复
            new_clean_name = _fix_missing_medical_char_before_yuan(old_clean_name)
            # 按分隔符处理
            new_clean_name = _process_clean_name_by_separators(new_clean_name, separators)

        # 解析省市区
        province, city, district = _parse_location_from_row(row)

        old_province = row.get("province")
        old_city = row.get("city")
        old_district = row.get("district")

        name_changed = new_clean_name != old_clean_name
        location_changed = (province, city, district) != (old_province, old_city, old_district)

        if name_changed or location_changed:
            update_cn_pure_name_clean_name_and_location(
                db_client, record_id, new_clean_name, province, city, district
            )
            stats["updated"] += 1
        else:
            stats["skipped"] += 1

        stats["processed"] += 1
    except Exception as e:
        stats["error"] += 1
        stats["processed"] += 1
        logger.error(
            "CN_PURE clean_name 处理失败: id=%s, clean_name=%s, error=%s",
            row.get("id"),
            row.get("clean_name"),
            e,
            exc_info=True,
        )
    return stats


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "CN_PURE清理",
    separators: Optional[List[str]] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的 CN_PURE 记录，清理 clean_name 并回写省市区。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 清理配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        separators: 分隔符列表
        pbar_lock: 进度条线程锁

    Returns:
        包含 processed, updated, skipped, error 的字典
    """
    if separators is None:
        separators = DEFAULT_SEPARATORS

    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    total = end_idx - start_idx + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="条",
        position=position,
        leave=True,
    )

    try:
        db_client = SQLiteClient(
            config.database_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_cn_pure_names_range(
            db_client, start_idx, end_idx
        )

        for row in rows:
            row_stats = _process_cn_pure_row(logger, db_client, row, separators)
            for key in stats:
                stats[key] += row_stats.get(key, 0)
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_PURE 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        with _lock:
            pbar.close()
        if db_client is not None:
            db_client.close()
    return stats
