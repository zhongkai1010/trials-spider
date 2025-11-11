"""CDE 数据抓取日志格式化模块

提供日志消息格式化函数。
"""


def format_thread_start(thread_id: int, start_page: int, end_page: int) -> str:
    """格式化线程开始处理日志"""
    return f"线程 {thread_id} 开始处理：第 {start_page} 到 {end_page} 项"


def format_page_saved(
    thread_id: int, start_page: int, end_page: int, page_num: int, filepath: str
) -> str:
    """格式化页面保存日志"""
    return f"处理【线程 {thread_id}】【{start_page}-{end_page}】【{page_num}】 页面已保存到: {filepath}"


def format_page_error(thread_id: int, page_num: int, error: Exception) -> str:
    """格式化页面处理错误日志"""
    return f"线程 {thread_id} 处理第 {page_num} 页时出错: {error}"


def format_thread_complete(
    thread_id: int, processed_count: int, total_pages: int
) -> str:
    """格式化线程完成日志"""
    return f"线程 {thread_id} 完成：处理了 {processed_count}/{total_pages} 页"


def format_avg_pages_per_thread(total_pages: int, max_workers: int) -> str:
    """格式化平均每个线程处理页数日志"""
    return f"平均每个线程处理: {total_pages // max_workers} 页"


def format_extra_pages(total_pages: int, max_workers: int) -> str:
    """格式化多余页面分配日志"""
    return f"多余页面分配: {total_pages % max_workers} 页"


def format_task_range(thread_num: int, start: int, end: int, count: int) -> str:
    """格式化任务范围日志"""
    return f"  线程 {thread_num}: 第 {start} 到 {end} 项 (共 {count} 项)"


def format_browser_connection_error_exit(
    thread_id: int, start_page: int, end_page: int, processed_count: int
) -> str:
    """格式化浏览器连接错误退出日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 已处理页数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 检测到浏览器连接错误，"
        f"已处理 {processed_count} 页，正在退出..."
    )


def format_browser_resources_cleared(thread_id: int) -> str:
    """格式化浏览器资源引用已清空日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 已清空浏览器资源引用，准备返回结果..."


def format_result_built(thread_id: int) -> str:
    """格式化结果已构建日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 结果已构建，正在退出函数..."


def format_cleanup_browser_resources_error(thread_id: int, error: Exception) -> str:
    """格式化清理浏览器资源异常日志

    Args:
        thread_id: 线程ID
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} 清理浏览器资源时发生异常（已忽略）："
        f"{type(error).__name__} - {str(error)}"
    )

