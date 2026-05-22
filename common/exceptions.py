"""Worker 异常类

提供结构化的错误信息，便于定位问题和日志分析。
"""

from typing import Any, Dict, Optional


class WorkerError(Exception):
    """Worker 执行异常
    
    包含结构化的错误信息，便于问题定位。
    """
    
    def __init__(
        self,
        code: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        """
        Args:
            code: 错误代码，便于分类和过滤
            message: 错误描述信息
            context: 上下文信息（如页码、线程ID、URL等）
            cause: 原始异常对象
        """
        self.code = code
        self.message = message
        self.context = context or {}
        self.cause = cause
        
        # 构建完整错误消息
        context_str = self._format_context()
        full_message = f"[{code}] {message}"
        if context_str:
            full_message += f" | {context_str}"
        
        super().__init__(full_message)
    
    def _format_context(self) -> str:
        """格式化上下文信息"""
        if not self.context:
            return ""
        return "; ".join([f"{k}={v}" for k, v in self.context.items()])
    
    def __str__(self) -> str:
        """返回完整的错误字符串"""
        return super().__str__()


class ConfigError(WorkerError):
    """配置错误"""
    
    def __init__(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__("CONFIG_ERROR", message, context, cause)


class BrowserError(WorkerError):
    """浏览器操作错误"""
    
    def __init__(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__("BROWSER_ERROR", message, context, cause)


class ScrapeError(WorkerError):
    """数据抓取错误"""
    
    def __init__(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__("SCRAPE_ERROR", message, context, cause)


class DatabaseError(WorkerError):
    """数据库操作错误"""
    
    def __init__(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__("DATABASE_ERROR", message, context, cause)


class ValidationError(WorkerError):
    """数据验证错误"""
    
    def __init__(
        self,
        message: str,
        context: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        super().__init__("VALIDATION_ERROR", message, context, cause)


class WorkerStepExit(Exception):
    """步骤内校验或加载失败，由 ``execute()`` 捕获并转为空结果返回。"""


# 配置/校验类中断：execute() 捕获后返回 empty_result（无 error 或 ok=False）
STEP_ABORT_EXCEPTIONS: tuple[type[Exception], ...] = (
    WorkerStepExit,
    ConfigError,
    ValidationError,
)
