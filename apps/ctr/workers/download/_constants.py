"""download worker 专用常量。"""

# URL
URL_PARAM_PROJ = "proj"

# 文件
FILE_EXTENSION_HTML = ".html"

# 页面加载
PAGE_LOAD_STATE_DOMCONTENTLOADED = "domcontentloaded"
PAGE_LOAD_STATE_LOAD = "load"
PAGE_LOAD_STATE_NETWORKIDLE = "networkidle"
DEFAULT_PAGE_LOAD_STRATEGY = PAGE_LOAD_STATE_NETWORKIDLE

# 结果字典键
RESULT_KEY_THREAD_ID = "thread_id"
RESULT_KEY_START_INDEX = "start_index"
RESULT_KEY_END_INDEX = "end_index"
RESULT_KEY_TOTAL_PROCESSED = "total_processed"
RESULT_KEY_SUCCESS_COUNT = "success_count"
RESULT_KEY_ERROR_COUNT = "error_count"
RESULT_KEY_STATUS = "status"
RESULT_STATUS_COMPLETED = "completed"

# 正则
SCRIPT_TAG_PATTERN = r"<script\b[^>]*>.*?</script>"
