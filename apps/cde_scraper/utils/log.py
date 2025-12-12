"""
CDE 数据抓取日志格式化模块

提供日志格式化函数，供 CDE 数据抓取程序使用。
日志配置和管理功能请使用 common.log 模块。
"""


# =============================================================================
# 日志格式化函数
# =============================================================================


def format_task_range_start(worker_id: int, start_index: int, end_index: int) -> str:
    """格式化任务范围开始执行日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {worker_id} 范围[{start_index}-{end_index}] 开始执行"


def format_task_range_complete(
    worker_id: int,
    start_index: int,
    end_index: int,
    processed_count: int,
    success_count: int,
    fail_count: int,
) -> str:
    """格式化任务范围完成日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）
        processed_count: 已处理数量
        success_count: 成功数量
        fail_count: 失败数量

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 完成处理: "
        f"成功 {success_count}, 失败 {fail_count}, 总计 {processed_count}"
    )


def format_task_range_interrupted(
    worker_id: int,
    start_index: int,
    end_index: int,
    processed_count: int,
    total_pages: int,
) -> str:
    """格式化任务范围因用户中断退出日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）
        processed_count: 已处理数量
        total_pages: 总数量

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 因用户中断退出: "
        f"已完成 {processed_count}/{total_pages} 页"
    )


def format_page_save_success(
    worker_id: int,
    start_index: int,
    end_index: int,
    page_num: int,
    filepath: str,
) -> str:
    """格式化页面保存成功日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号
        filepath: 保存的文件路径

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 当前第{page_num}项 "
        f"页面已保存到: {filepath}"
    )


def format_page_process_success(
    worker_id: int, start_index: int, end_index: int, page_num: int
) -> str:
    """格式化页面处理成功日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 当前第{page_num}项 处理成功"
    )


def format_page_process_error(
    worker_id: int,
    start_index: int,
    end_index: int,
    page_num: int,
    error: Exception,
) -> str:
    """格式化页面处理错误日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 当前第{page_num}项 处理失败: "
        f"{error_type} - {error}"
    )


def format_page_none_error(
    worker_id: int, start_index: int, end_index: int, page_num: int
) -> str:
    """格式化页面对象为 None 错误日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        page_num: 当前页面号

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 页面对象为 None，"
        f"无法处理第 {page_num} 页，跳过"
    )


def format_shutdown_signal_detected(
    worker_id: int, start_index: int, end_index: int
) -> str:
    """格式化检测到关闭信号日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 检测到关闭信号，正在退出..."
    )


def format_browser_connection_error(
    worker_id: int, start_index: int, end_index: int
) -> str:
    """格式化浏览器连接错误日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 检测到浏览器连接错误，"
        f"通知所有线程退出"
    )


def format_cleanup_browser_resources_error(
    worker_id: int, start_index: int, end_index: int, error: Exception
) -> str:
    """格式化清理浏览器资源异常日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 清理浏览器资源时发生异常: "
        f"{type(error).__name__} - {error}"
    )


def format_cleanup_duration_warning(
    worker_id: int, start_index: int, end_index: int, duration_ms: int
) -> str:
    """格式化资源清理耗时警告日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        duration_ms: 清理耗时（毫秒）

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {worker_id} 范围[{start_index}-{end_index}] 资源清理耗时较长: {duration_ms}ms"


def format_task_end(
    worker_id: int, start_index: int, end_index: int, processed_count: int
) -> str:
    """格式化任务结束日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        processed_count: 已处理数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {worker_id} 范围[{start_index}-{end_index}] 结束线程，共处理 {processed_count} 个"


def format_unhandled_exception(
    worker_id: int, start_index: int, end_index: int, error: Exception
) -> str:
    """格式化未处理异常日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] 发生未处理的异常: "
        f"{error_type} - {error}"
    )


def format_thread_assignment(
    worker_id: int, start_index: int, end_index: int, count: int
) -> str:
    """格式化线程分配日志

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置
        end_index: 结束位置
        count: 分配的数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"分配线程 {worker_id} 处理范围[{start_index}-{end_index}]，共 {count} 个"


def format_thread_wait_start(remaining_count: int) -> str:
    """格式化开始等待线程完成日志

    Args:
        remaining_count: 剩余线程数

    Returns:
        str: 格式化后的日志消息
    """
    return f"开始等待所有线程完成，剩余线程数: {remaining_count}"


def format_thread_execution_error(
    worker_id: int | None,
    start_index: int | None,
    end_index: int | None,
    error: Exception,
    remaining_count: int,
    cancelled: bool = False,
) -> str:
    """格式化线程执行异常日志

    Args:
        worker_id: 工作线程 ID（可能为空）
        start_index: 起始位置（可能为空）
        end_index: 结束位置（可能为空）
        error: 异常对象
        remaining_count: 剩余线程数
        cancelled: 是否为被取消的 future

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    range_info = (
        f"线程 {worker_id} 范围[{start_index}-{end_index}] "
        if worker_id is not None and start_index is not None and end_index is not None
        else ""
    )
    status_prefix = "线程被取消" if cancelled else "线程执行异常"
    return (
        f"{range_info}{status_prefix}: {error_type} - {error}, 剩余: {remaining_count}"
    )
