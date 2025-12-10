"""CDE 数据抓取常量定义模块

集中管理所有硬编码的字符串常量，包括应用名称、线程状态、结果键等，便于维护和修改。
"""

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
