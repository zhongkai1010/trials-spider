"""CHICTR 下载任务工具函数模块

提供日志格式化等工具函数。
"""


def format_task_range(task_num: int, start: int, end: int, count: int) -> str:
    """格式化任务范围日志

    Args:
        task_num: 任务编号
        start: 起始索引
        end: 结束索引
        count: 数据条数

    Returns:
        str: 格式化后的日志消息
    """
    return f"  任务 {task_num}: 索引 {start + 1} 到 {end} (共 {count} 条)"


def format_download_start(total_count: int, max_workers: int) -> str:
    """格式化下载任务开始日志

    Args:
        total_count: 总数据条数
        max_workers: 线程数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"开始下载任务，共 {total_count} 条数据，使用 {max_workers} 个线程..."


def format_thread_start(thread_id: int, start_index: int, end_index: int) -> str:
    """格式化线程开始处理日志

    Args:
        thread_id: 线程ID
        start_index: 起始索引（从0开始，显示时转换为从1开始）
        end_index: 结束索引（不包含，显示时转换为从1开始）

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 开始处理索引范围：{start_index + 1} 到 {end_index}"


def format_trial_complete(
    thread_id: int, registration_number: str, success: bool
) -> str:
    """格式化单条试验处理完成日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号
        success: 是否成功

    Returns:
        str: 格式化后的日志消息
    """
    status = "完成" if success else "失败"
    return f"线程 {thread_id} 处理{status}：注册号={registration_number}"
