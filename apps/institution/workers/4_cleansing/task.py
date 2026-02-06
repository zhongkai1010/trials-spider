"""机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import logging
from typing import Dict, List, Optional


def task(
    start_idx: int,
    end_idx: int,
    process_id: int,
    database_path: str,
    use_wal_mode: bool,
    separators: Optional[List[str]] = None,
) -> Dict[str, int]:
    """处理指定区间的CN_PURE记录，清理clean_name字段。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        process_id: 进程ID（用于日志）
        database_path: 数据库路径
        use_wal_mode: 是否使用WAL模式
        separators: 分隔符列表，如果为None则使用默认值

    Returns:
        包含 processed, updated, skipped, error 的字典
    """
    # 在函数内部导入，避免多进程时的导入问题
    from apps.institution.workers.cn_name import _process_cn_pure_range

    logger = logging.getLogger(__name__)
    if separators is None:
        separators = [" ", "医院", "中心", "学院", "醫院"]
    
    stats = _process_cn_pure_range(
        logger,
        database_path,
        use_wal_mode,
        start_idx,
        end_idx,
        process_id,
        separators,
    )
    return stats
