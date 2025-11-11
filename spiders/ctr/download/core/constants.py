"""CHICTR 下载常量定义模块

优化点 #9 - 魔法字符串提取为配置或常量：集中管理所有硬编码的字符串常量，
包括 URL、文件扩展名、URL 参数名等，便于维护和修改。
"""

# =============================================================================
# URL 相关常量
# =============================================================================

# 默认基础 URL
BASE_URL = "https://www.chictr.org.cn/showproj.html"

# URL 参数名
URL_PARAM_PROJ = "proj"

# =============================================================================
# 文件相关常量
# =============================================================================

# 文件扩展名
FILE_EXTENSION_HTML = ".html"

# =============================================================================
# 页面加载策略常量
# =============================================================================

# 页面加载状态（优化点 #4 - 页面加载等待策略优化）
PAGE_LOAD_STATE_DOMCONTENTLOADED = "domcontentloaded"
PAGE_LOAD_STATE_LOAD = "load"
PAGE_LOAD_STATE_NETWORKIDLE = "networkidle"

# 默认页面加载策略
DEFAULT_PAGE_LOAD_STRATEGY = PAGE_LOAD_STATE_NETWORKIDLE

# =============================================================================
# 结果字典键名常量
# =============================================================================

# 处理结果字典键名
RESULT_KEY_THREAD_ID = "thread_id"
RESULT_KEY_TOTAL_PROCESSED = "total_processed"
RESULT_KEY_SUCCESS_COUNT = "success_count"
RESULT_KEY_ERROR_COUNT = "error_count"
RESULT_KEY_STATUS = "status"
RESULT_KEY_START_INDEX = "start_index"
RESULT_KEY_END_INDEX = "end_index"

# 结果状态值
RESULT_STATUS_COMPLETED = "completed"

# =============================================================================
# 正则表达式常量
# =============================================================================

# Script 标签正则表达式模式（用于过滤 HTML）
SCRIPT_TAG_PATTERN = r"<script\b[^>]*>.*?</script>"

