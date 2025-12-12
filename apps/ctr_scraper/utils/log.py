import os
import sys

# 将项目根目录加入 sys.path，便于导入 common 包
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402
from common.log import (  # type: ignore
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)


# =============================================================================
# 日志格式化函数
# =============================================================================


def format_page_range_start(thread_id: int, start_page: int, end_page: int) -> str:
    """格式化页面范围处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页
        end_page: 结束页

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 开始处理页面范围：第 {start_page} 页到第 {end_page} 页"


def format_page_start(
    thread_id: int, start_page: int, end_page: int, page_num: int
) -> str:
    """格式化单页处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 开始处理第 {page_num} 页"


def format_page_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    page_num: int,
    success_count: int,
    error_count: int,
) -> str:
    """格式化单页处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        success_count: 成功数量
        error_count: 失败数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 完成第 {page_num} 页：成功={success_count}, 失败={error_count}"


def format_page_error(
    thread_id: int, start_page: int, end_page: int, page_num: int, error: Exception
) -> str:
    """格式化单页处理错误日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理第 {page_num} 页时出错: "
        f"{error_type} - {error}"
    )


def format_page_range_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    processed_count: int,
    total_success: int,
    total_error: int,
) -> str:
    """格式化页面范围处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 处理页数
        total_success: 总成功数
        total_error: 总失败数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理完成："
        f"总页数={processed_count}, 成功={total_success}, 失败={total_error}"
    )


def format_database_close_error(thread_id: int, error: Exception) -> str:
    """格式化数据库关闭错误日志

    Args:
        thread_id: 线程ID
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 关闭数据库连接时出错: {error}"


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
