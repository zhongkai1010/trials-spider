"""CDE 数据比较单任务逻辑

每个线程负责一个记录范围：执行数据比较任务，处理比较结果，并更新相关记录。
"""

import logging
from typing import Dict

from tqdm import tqdm

from constants import APP_NAME

from common.sqlite import DatabaseConfig, SQLiteClient


def task(
    start_index: int,
    end_index: int,
    process_id: int,
    database_path: str,
    logger: logging.Logger,
    use_wal_mode: bool = True,
    busy_timeout_ms: int = 30000,
    position: int = 0,
) -> Dict[str, int]:
    """处理 [start_index, end_index] 范围内需要比较的记录，执行比较任务。

    步骤1: 初始化进度条与数据库连接，拉取需要比较的记录
    步骤2: 遍历每条记录，执行比较任务
    步骤3: 处理比较结果，更新相关记录

    Args:
        start_index: 起始索引（含）
        end_index: 结束索引（含）
        process_id: 线程/进程标识，用于日志
        database_path: 数据库文件路径
        logger: 日志对象
        use_wal_mode: 是否启用 WAL
        position: tqdm 进度条纵向位置

    Returns:
        {"processed": 总条数, "success": 成功数, "error": 失败数}
    """
    total = end_index - start_index + 1
    # 步骤1: 初始化进度条与数据库连接，并拉取 [start_index, end_index] 内需要比较的记录
    pbar = tqdm(
        total=total,
        desc=f"{APP_NAME}-比较[{start_index}-{end_index}]",
        unit="条",
        ncols=120,
        position=position,
        leave=True,
    )
    success_count = 0
    error_count = 0
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )
    db = SQLiteClient(database_path, config)

    try:
        offset = start_index
        limit = total
        # 这里应该调用一个拉取需要比较记录的函数
        # 例如：rows = fetch_cde_trials_to_compare_range(db, offset, limit)
        # 暂时使用空列表作为占位，需要根据实际需求实现
        rows = []
        for r in rows:
            # 获取记录标识，例如注册号
            reg = r.get("registration_number")
            if not reg:
                error_count += 1
                pbar.update(1)
                continue
            try:
                # 步骤2: 执行比较任务
                # 这里应该实现具体的比较逻辑
                # 例如：compare_result = compare_cde_trial(r)

                # 步骤3: 处理比较结果，更新相关记录
                # 例如：update_cde_trial_compare_result(db, reg, compare_result)

                success_count += 1
            except Exception as e:
                error_count += 1
                logger.error(
                    "线程 %d: registration_number=%s 比较失败: %s",
                    process_id,
                    reg,
                    e,
                    exc_info=True,
                )
            pbar.set_postfix(注册号=reg[:20] if reg else "")
            pbar.update(1)
        logger.info(
            "线程 %d: 范围 [%d-%d] 完成，成功=%d，失败=%d",
            process_id,
            start_index,
            end_index,
            success_count,
            error_count,
        )
    finally:
        db.close()
        pbar.close()

    return {
        "processed": success_count + error_count,
        "success": success_count,
        "error": error_count,
    }
