"""CDE 数据抓取常量定义模块

集中管理所有硬编码的字符串常量，包括应用名称、线程状态、结果键等，便于维护和修改。
"""

from pathlib import Path
from typing import List, TypedDict

# =============================================================================
# 应用名称常量
# =============================================================================

# CDE 临床试验数据采集应用名称
APP_NAME = "CDE临床试验数据采集"

# =============================================================================
# 任务状态常量
# =============================================================================

# 任务状态值
TASK_STATUS_COMPLETED = "completed"
TASK_STATUS_USER_INTERRUPTED = "user_interrupted"
TASK_STATUS_BROWSER_CONNECTION_ERROR = "browser_connection_error"

# =============================================================================
# 结果字典键名常量
# =============================================================================

# 处理结果字典键名
RESULT_KEY_THREAD_ID = "thread_id"
RESULT_KEY_WORKER_ID = "worker_id"
RESULT_KEY_TOTAL_PROCESSED = "total_processed"
RESULT_KEY_PROCESSED_COUNT = "processed_count"
RESULT_KEY_SUCCESS_COUNT = "success_count"
RESULT_KEY_ERROR_COUNT = "error_count"
RESULT_KEY_FAIL_COUNT = "fail_count"
RESULT_KEY_STATUS = "status"
RESULT_KEY_START_PAGE = "start_page"
RESULT_KEY_END_PAGE = "end_page"
RESULT_KEY_START_INDEX = "start_index"
RESULT_KEY_END_INDEX = "end_index"

# 结果状态值
RESULT_STATUS_COMPLETED = "completed"
RESULT_STATUS_USER_INTERRUPTED = "user_interrupted"
RESULT_STATUS_BROWSER_CONNECTION_ERROR = "browser_connection_error"

# =============================================================================
# 超时和等待时间常量（毫秒）
# =============================================================================

# 默认页面导航超时时间（毫秒）
DEFAULT_PAGE_NAVIGATION_TIMEOUT = 60000

# 页面刷新后等待稳定时间（秒）
PAGE_REFRESH_STABILIZE_DELAY = 1

# 重试等待间隔（秒）
RETRY_WAIT_INTERVAL = 0.5

# =============================================================================
# 类型定义
# =============================================================================


class ScraperConfig(TypedDict, total=False):
    """抓取任务配置字典类型定义。

    使用 TypedDict 提供类型安全，所有字段都是可选的（total=False），
    因为配置可能来自配置文件，某些字段可能缺失。
    """

    # 任务配置
    enabled: bool  # 是否启用
    max_page: int  # 最大处理页面数
    save_dir: Path  # HTML 保存目录

    # 线程配置
    max_workers: int  # 最大工作线程数

    # 浏览器配置
    target_url: str  # 目标 URL
    headless: bool  # 是否无头模式
    slow_mo: int  # 慢速模式延迟（毫秒）
    page_timeout: int  # 页面超时时间（毫秒）
    viewport_width: int  # 视口宽度（像素）
    viewport_height: int  # 视口高度（像素）
    locale: str  # 语言环境
    timezone: str  # 时区
    permissions: List[str]  # 权限列表

    # 重试配置
    max_retries: int  # 翻页最大重试次数
    max_refresh_retries: int  # 刷新页面最大重试次数
    filename_retry_limit: int  # 文件名获取最大重试次数
