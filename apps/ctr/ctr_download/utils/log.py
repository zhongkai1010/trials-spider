"""
日志格式化函数模块（apps 版）

提供 CTR 下载相关的日志格式化函数，供 apps/ctr_download 使用。
日志配置函数已统一放在 common/log.py 中，请从 common.log 导入。
"""


# =============================================================================
# 日志格式化函数
# =============================================================================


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


def format_batch_update_success(thread_id: int, updated_count: int) -> str:
    """格式化批量更新成功日志

    Args:
        thread_id: 线程ID
        updated_count: 更新数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 批量更新 {updated_count} 条记录的 is_download 字段"


def format_batch_update_fallback(thread_id: int, error: Exception) -> str:
    """格式化批量更新失败回退日志

    Args:
        thread_id: 线程ID
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 批量更新失败，回退到逐条更新: {error}"


def format_database_close_error(thread_id: int, error: Exception) -> str:
    """格式化数据库关闭错误日志

    Args:
        thread_id: 线程ID
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 关闭数据库连接时出错: {error}"


def format_download_error(
    thread_id: int, registration_number: str, error: Exception
) -> str:
    """格式化下载错误日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 下载失败：注册号={registration_number}, 错误={error}"


def format_update_is_download_error(
    thread_id: int, registration_number: str, error: Exception
) -> str:
    """格式化更新 is_download 字段错误日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 更新 is_download 失败：注册号={registration_number}, 错误={error}"
