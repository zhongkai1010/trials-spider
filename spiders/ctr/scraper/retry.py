"""CHICTR 数据抓取重试机制模块

提供重试机制，支持配置化重试次数和间隔，区分可重试和不可重试错误。
优化点 #13 - 缺少重试机制：提供统一的重试机制，提高任务成功率。
"""

import time
from typing import Any, Callable, Dict, List, Optional, Tuple, Type


class RetryConfig:
    """重试配置类

    封装重试相关的配置参数。
    """

    def __init__(
        self,
        max_retries: int = 3,
        retry_interval: float = 1.0,
        retry_backoff_factor: float = 1.5,
        max_retry_interval: float = 10.0,
        retryable_exceptions: Optional[Tuple[Type[Exception], ...]] = None,
        non_retryable_exceptions: Optional[Tuple[Type[Exception], ...]] = None,
    ):
        """
        初始化重试配置

        Args:
            max_retries: 最大重试次数（默认 3）
            retry_interval: 初始重试间隔（秒，默认 1.0）
            retry_backoff_factor: 重试退避因子（默认 1.5）
            max_retry_interval: 最大重试间隔（秒，默认 10.0）
            retryable_exceptions: 可重试的异常类型元组
            non_retryable_exceptions: 不可重试的异常类型元组
        """
        self.max_retries = max_retries
        self.retry_interval = retry_interval
        self.retry_backoff_factor = retry_backoff_factor
        self.max_retry_interval = max_retry_interval
        self.retryable_exceptions = retryable_exceptions or (
            TimeoutError,
            RuntimeError,
            ConnectionError,
        )
        self.non_retryable_exceptions = non_retryable_exceptions or (
            ValueError,
            SystemExit,
            KeyboardInterrupt,
        )

    @classmethod
    def from_config(cls, config: Dict) -> "RetryConfig":
        """从配置字典创建重试配置

        Args:
            config: 配置字典，包含以下可选键：
                - retry_max_retries: 最大重试次数（默认 3）
                - retry_interval: 初始重试间隔（秒，默认 1.0）
                - retry_backoff_factor: 重试退避因子（默认 1.5）
                - retry_max_interval: 最大重试间隔（秒，默认 10.0）

        Returns:
            RetryConfig 实例
        """
        return cls(
            max_retries=config.get("retry_max_retries", 3),
            retry_interval=config.get("retry_interval", 1.0),
            retry_backoff_factor=config.get("retry_backoff_factor", 1.5),
            max_retry_interval=config.get("retry_max_interval", 10.0),
        )


def is_retryable_error(error: Exception, retry_config: RetryConfig) -> Tuple[bool, str]:
    """判断错误是否可重试

    Args:
        error: 异常对象
        retry_config: 重试配置

    Returns:
        Tuple[bool, str]: (是否可重试, 原因说明)
    """
    error_type = type(error)

    # 检查是否是不可重试的异常
    if retry_config.non_retryable_exceptions:
        for non_retryable_type in retry_config.non_retryable_exceptions:
            if issubclass(error_type, non_retryable_type):
                return False, f"异常类型 {error_type.__name__} 不可重试"

    # 检查是否是可重试的异常
    if retry_config.retryable_exceptions:
        for retryable_type in retry_config.retryable_exceptions:
            if issubclass(error_type, retryable_type):
                return True, f"异常类型 {error_type.__name__} 可重试"

    # 默认：根据异常类型判断
    # TimeoutError, RuntimeError, ConnectionError 等通常可重试
    # ValueError, SystemExit, KeyboardInterrupt 等通常不可重试
    if isinstance(error, (TimeoutError, RuntimeError, ConnectionError)):
        return True, f"异常类型 {error_type.__name__} 可重试（默认）"

    return False, f"异常类型 {error_type.__name__} 不可重试（默认）"


def retry_with_backoff(
    func: Callable[[], Any],
    retry_config: RetryConfig,
    logger=None,
    context: str = "操作",
    thread_id: int = 0,
) -> Tuple[bool, Any, List[Dict[str, Any]]]:
    """使用指数退避策略重试函数

    优化点 #13 - 缺少重试机制：提供统一的重试机制，支持配置化重试次数和间隔。

    Args:
        func: 要重试的函数（无参数）
        retry_config: 重试配置
        logger: 日志记录器（可选）
        context: 操作上下文描述（用于日志）
        thread_id: 线程ID（用于日志）

    Returns:
        Tuple[bool, Any, List[Dict]]: (是否成功, 返回值或异常, 重试历史)
            - 是否成功: True=成功，False=失败
            - 返回值或异常: 成功时返回函数返回值，失败时返回最后一次异常
            - 重试历史: 包含每次重试的详细信息（尝试次数、异常、间隔等）
    """
    retry_history: List[Dict[str, Any]] = []
    last_exception = None
    current_interval = retry_config.retry_interval

    for attempt in range(retry_config.max_retries + 1):
        try:
            result = func()
            # 成功，记录重试历史（如果有重试）
            if attempt > 0:
                retry_history.append(
                    {
                        "attempt": attempt + 1,
                        "status": "success",
                        "message": "重试成功",
                    }
                )
                if logger:
                    logger.info(
                        f"线程 {thread_id} {context} 在第 {attempt + 1} 次尝试时成功"
                    )
            return True, result, retry_history

        except Exception as e:
            last_exception = e
            is_retryable, reason = is_retryable_error(e, retry_config)

            # 记录重试历史
            retry_info = {
                "attempt": attempt + 1,
                "status": "failed",
                "exception_type": type(e).__name__,
                "exception_message": str(e),
                "is_retryable": is_retryable,
                "reason": reason,
            }

            if not is_retryable:
                # 不可重试，立即返回
                retry_info["action"] = "不重试"
                retry_history.append(retry_info)
                if logger:
                    logger.warning(
                        f"线程 {thread_id} {context} 失败（不可重试）：{type(e).__name__} - {str(e)}"
                    )
                return False, e, retry_history

            # 可重试，但已达到最大重试次数
            if attempt >= retry_config.max_retries:
                retry_info["action"] = "达到最大重试次数"
                retry_history.append(retry_info)
                if logger:
                    logger.error(
                        f"线程 {thread_id} {context} 失败（已重试 {retry_config.max_retries} 次）："
                        f"{type(e).__name__} - {str(e)}"
                    )
                return False, e, retry_history

            # 可重试，记录并等待后重试
            retry_info["action"] = "等待后重试"
            retry_info["retry_interval"] = current_interval
            retry_history.append(retry_info)

            if logger:
                logger.warning(
                    f"线程 {thread_id} {context} 失败（第 {attempt + 1} 次尝试），"
                    f"{current_interval:.1f}秒后重试：{type(e).__name__} - {str(e)}"
                )

            # 等待后重试（使用指数退避）
            time.sleep(current_interval)
            current_interval = min(
                current_interval * retry_config.retry_backoff_factor,
                retry_config.max_retry_interval,
            )

    # 理论上不会到达这里，但为了类型安全
    return False, last_exception, retry_history
