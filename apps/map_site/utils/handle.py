"""
处理工具模块

提供数据后处理功能，如 clean_name 字段的分割处理等。
"""

import logging
from typing import Dict, List, Optional

from common.sqlite import SQLiteClient
from tqdm import tqdm


def process_cn_pure_clean_name_by_separators(
    db: SQLiteClient,
    logger: logging.Logger,
    pbar: Optional[tqdm] = None,
    separators: Optional[List[str]] = None,
) -> Dict[str, int]:
    """处理 map_site_name_cn_pure 表的 clean_name 字段

    按分隔符数组依次分割，取第一个部分并保留分隔符。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
        pbar: 可选的进度条对象，如果提供则使用，否则内部创建
        separators: 分隔符数组，默认为 [" ", "医院", "中心", "学院"]

    Returns:
        Dict[str, int]: 处理统计结果
            {
                'success': 成功数量,
                'updated': 更新数量,
                'error': 失败数量
            }
    """
    if separators is None:
        separators = [" ", "医院", "中心", "学院", "醫院"]

    # 查询所有记录
    logger.info("开始查询 map_site_name_cn_pure 表中所有记录...")
    query_sql = """
        SELECT id, clean_name
        FROM map_site_name_cn_pure
        WHERE clean_name IS NOT NULL
          AND clean_name != ''
    """
    rows = db.query(query_sql)
    total_count = len(rows)
    logger.info("查询完成，找到 %d 条记录", total_count)

    if total_count == 0:
        logger.info("没有需要处理的记录")
        return {"success": 0, "updated": 0, "error": 0}

    # 处理记录
    logger.info("开始处理记录...")
    success_count = 0
    error_count = 0
    updated_count = 0

    # 如果没有提供进度条，则创建新的进度条
    create_pbar = pbar is None
    if create_pbar:
        pbar = tqdm(
            total=total_count,
            desc="处理 clean_name",
            unit="条",
            ncols=100,
            disable=False,
        )

    try:
        for row in rows:
            record_id = row["id"]
            old_clean_name = row["clean_name"]

            try:
                # 初始值
                new_clean_name = old_clean_name if old_clean_name else ""

                # 如果文字中间有"号"，就按"号"进行分割，取第2个元素
                if new_clean_name and "号" in new_clean_name:
                    parts = new_clean_name.split("号")
                    if len(parts) >= 2:
                        second_part = parts[1].strip()
                        if second_part:  # 如果第2个元素不为空字符串
                            new_clean_name = second_part

                # 遍历分隔符数组，依次分割取第一个，并保留分隔符
                for separator in separators:
                    if new_clean_name and separator in new_clean_name:
                        # 特殊情况：如果"医院"和"中心"同时存在，就不按"中心"分割
                        if separator == "中心" and "医院" in new_clean_name:
                            continue
                        # 特殊情况：如果"医院"和"学院"同时存在，就不按"学院"分割
                        if separator == "学院" and "医院" in new_clean_name:
                            continue

                        # 分割并保留分隔符
                        parts = new_clean_name.split(separator, 1)
                        new_clean_name = parts[0] + separator

                        # 特殊处理：如果分隔符是"医院"且后面紧跟着")"，则一起保留
                        if separator == "医院" and len(parts) > 1:
                            remaining = parts[1]
                            if remaining.startswith(")"):
                                new_clean_name += ")"

                # 最后处理：去除名称中的所有空格
                if new_clean_name:
                    new_clean_name = new_clean_name.replace(" ", "")

                # 如果新值和旧值不同，才更新
                if new_clean_name != old_clean_name:
                    update_sql = """
                        UPDATE map_site_name_cn_pure
                        SET clean_name = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """
                    db.execute_and_commit(update_sql, (new_clean_name, record_id))
                    updated_count += 1
                    success_count += 1
                else:
                    # 虽然不需要更新，但也算处理成功
                    success_count += 1

                if pbar:
                    pbar.update(1)
            except Exception as e:
                error_count += 1
                logger.error(
                    "处理记录失败: id=%d, clean_name=%s, error=%s",
                    record_id,
                    old_clean_name,
                    e,
                    exc_info=True,
                )
                if pbar:
                    pbar.update(1)
    finally:
        # 如果是我们创建的进度条，则关闭它
        if create_pbar and pbar:
            pbar.close()

    logger.info(
        "处理完成，成功 = %d 条，更新 = %d 条，失败 = %d 条",
        success_count,
        updated_count,
        error_count,
    )

    return {"success": success_count, "updated": updated_count, "error": error_count}
