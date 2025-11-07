"""CHICTR 数据抓取错误处理模块

提供异常处理和日志记录功能。
优化点 #6 - 异常信息详细化：统一记录异常类型、消息、堆栈等信息。

注意：浏览器错误检测函数（is_browser_error, is_browser_connection_error）
已迁移到 common.browser 模块，供所有程序公用。
"""

from typing import Any, Dict, Optional

# 从 common.browser 导入浏览器错误检测函数
from common.browser import is_browser_connection_error


def log_exception_details(
    error: Exception,
    context: str,
    thread_id: int,
    logger,
    level: str = "warning",
    additional_info: Optional[Dict[str, Any]] = None,
) -> None:
    """详细记录异常信息

    优化点 #6 - 异常信息详细化：统一记录异常类型、消息、堆栈等信息。

    Args:
        error: 异常对象
        context: 异常发生的上下文描述（如 "监听表格元素", "等待页面加载"）
        thread_id: 线程ID
        logger: 日志记录器
        level: 日志级别（"debug", "info", "warning", "error"）
        additional_info: 额外的上下文信息字典（可选）
    """
    error_type = type(error).__name__
    error_msg = str(error)
    error_module = getattr(error, "__module__", "unknown")

    # 构建详细的异常信息
    details = [
        f"异常类型: {error_type}",
        f"异常模块: {error_module}",
        f"异常消息: {error_msg}",
    ]

    # 添加额外信息
    if additional_info:
        for key, value in additional_info.items():
            details.append(f"{key}: {value}")

    # 获取异常堆栈（仅在 DEBUG 级别记录完整堆栈）
    import traceback

    if level == "debug":
        stack_trace = "".join(
            traceback.format_exception(type(error), error, error.__traceback__)
        )
        details.append(f"堆栈跟踪:\n{stack_trace}")

    # 构建完整日志消息
    log_message = f"线程 {thread_id} {context}时发生异常 - {'; '.join(details)}"

    # 根据级别记录日志
    if level == "debug":
        logger.debug(log_message)
    elif level == "info":
        logger.info(log_message)
    elif level == "error":
        logger.error(log_message)
    else:  # warning (默认)
        logger.warning(log_message)


def is_ignorable_exception(error: Exception) -> bool:
    """判断异常是否可忽略（不影响主流程）

    优化点 #6 - 异常信息详细化：区分可忽略异常和需处理异常。

    Args:
        error: 异常对象

    Returns:
        bool: 如果异常可忽略返回 True，否则返回 False
    """
    error_type = type(error).__name__
    error_msg = str(error).lower()

    # 可忽略的异常类型
    ignorable_types = [
        "TimeoutError",  # 超时异常（在某些场景下可忽略）
    ]

    # 可忽略的异常消息关键词
    ignorable_keywords = [
        "timeout",
        "already closed",
        "target closed",
        "context closed",
    ]

    # 检查异常类型
    if error_type in ignorable_types:
        return True

    # 检查异常消息
    if any(keyword in error_msg for keyword in ignorable_keywords):
        return True

    return False


def handle_listening_loop_error(
    error: Exception, thread_id: int, page_num: int, logger
) -> tuple[bool, bool]:
    """处理监听循环中的异常

    Args:
        error: 异常对象
        thread_id: 线程ID
        page_num: 页码
        logger: 日志记录器

    Returns:
        tuple: (should_break, should_continue)
            - should_break: 是否应该退出循环
            - should_continue: 是否应该继续下一次迭代
    """
    # SystemExit 应该重新抛出
    if isinstance(error, SystemExit):
        raise

    # 检查是否是浏览器连接异常
    if is_browser_connection_error(error):
        log_exception_details(
            error,
            "检测到浏览器连接异常，退出监听循环",
            thread_id,
            logger,
            level="error",
            additional_info={"页面": page_num},
        )
        return True, False  # 退出循环

    # 其他异常，记录详细信息但继续监听
    log_exception_details(
        error,
        "监听表格元素",
        thread_id,
        logger,
        level="warning",
        additional_info={"页面": page_num, "操作": "继续监听"},
    )
    return False, True  # 继续监听
