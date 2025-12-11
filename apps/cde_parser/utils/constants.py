"""
常量定义模块

提供应用程序中使用的常量、类型定义等。
"""

from pathlib import Path
from typing import List, TypedDict


# =============================================================================
# 常量定义
# =============================================================================

# 数据库重试配置
DB_MAX_RETRIES = 3  # 数据库操作最大重试次数
DB_RETRY_DELAY = 0.1  # 数据库重试初始延迟（秒）

# 进度更新配置
PROGRESS_UPDATE_TIMEOUT = 1  # 进度更新队列超时时间（秒）
PROGRESS_THREAD_JOIN_TIMEOUT = 2  # 进度更新线程等待超时时间（秒）
PROGRESS_THREAD_JOIN_TIMEOUT_SHORT = 1  # 进度更新线程等待超时时间（短，用于中断场景）

# 任务参数数量
TASK_ARGS_COUNT = 8  # 任务参数数量（不包含 progress_queue）

# 文件处理
FILE_ENCODING = "utf-8"  # 默认文件编码


# =============================================================================
# 类型定义
# =============================================================================


class ParserConfig(TypedDict, total=False):
    """解析器配置字典类型定义。

    使用 TypedDict 提供类型安全，所有字段都是可选的（total=False），
    因为配置可能来自配置文件，某些字段可能缺失。
    """

    # 文件配置
    parser_dir: Path  # 解析目录
    save_dir: Path  # 保存目录
    delete_source_file: bool  # 是否删除源文件

    # 数据库配置
    database_path: Path  # 数据库路径
    create_if_not_exists: bool  # 如果数据库不存在是否自动创建
    use_wal_mode: bool  # 是否启用 WAL 模式

    # 进程配置
    max_workers: int  # 最大并发进程数
    sort_by: str  # 文件排序字段
    sort_order: str  # 文件排序顺序


class ProcessResult(TypedDict):
    """进程处理结果字典类型定义。"""

    thread_id: int  # 进程ID
    start_index: int  # 起始索引
    end_index: int  # 结束索引
    total_processed: int  # 总处理数量
    success_count: int  # 成功处理数量
    error_count: int  # 失败处理数量
    status: str  # 状态
