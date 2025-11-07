"""CHICTR 数据抓取常量定义模块

优化点 #9 - 魔法字符串提取为配置或常量：集中管理所有硬编码的字符串常量，
包括 CSS 选择器、URL、数据字段名等，便于维护和修改。
"""

# =============================================================================
# URL 相关常量
# =============================================================================

# 基础 URL
BASE_URL = "https://www.chictr.org.cn/searchproj.html"

# URL 参数
URL_PARAM_PAGE = "page"
URL_PARAM_PROJ = "proj"
URL_PARAM_PROJ_PREFIX = "?proj="
URL_PARAM_SEPARATOR = "&"

# =============================================================================
# CSS 选择器常量
# =============================================================================

# 表格选择器
TABLE_SELECTOR = "body > div.pc-wrap > div > div.retrieve-box.p10 > table"

# 表格行选择器
TABLE_ROW_SELECTOR = "tbody > tr"

# 链接选择器
LINK_SELECTOR = "a"

# 单元格选择器
CELL_SELECTOR = "td"

# =============================================================================
# 数据字段名常量
# =============================================================================

# 数据字典字段名
FIELD_REGISTRATION_NUMBER = "registration_number"
FIELD_RESEARCH_TITLE = "research_title"
FIELD_INSTITUTION = "institution"
FIELD_ID = "id"
FIELD_RESEARCH_TYPE = "research_type"
FIELD_REGISTRATION_TIME = "registration_time"

# 数据字段列表（按表格列顺序）
DATA_FIELDS = [
    FIELD_REGISTRATION_NUMBER,
    FIELD_RESEARCH_TITLE,
    FIELD_INSTITUTION,
    FIELD_ID,
    FIELD_RESEARCH_TYPE,
    FIELD_REGISTRATION_TIME,
]

# =============================================================================
# 页面状态常量
# =============================================================================

# 页面加载状态（优化点 #4 - 页面加载等待策略优化）
PAGE_LOAD_STATE_DOMCONTENTLOADED = "domcontentloaded"
PAGE_LOAD_STATE_LOAD = "load"
PAGE_LOAD_STATE_NETWORKIDLE = "networkidle"

# 默认页面加载策略
DEFAULT_PAGE_LOAD_STRATEGY = PAGE_LOAD_STATE_NETWORKIDLE

# =============================================================================
# 表格处理常量
# =============================================================================

# 表格列索引（从 1 开始）
COLUMN_INDEX_REGISTRATION_NUMBER = 1
COLUMN_INDEX_RESEARCH_TITLE = 2
COLUMN_INDEX_INSTITUTION = 3  # 第三列包含标题、机构和ID
COLUMN_INDEX_RESEARCH_TYPE = 4
COLUMN_INDEX_REGISTRATION_TIME = 5

# 表格行处理起始索引（跳过表头）
TABLE_ROW_START_INDEX = 2

# =============================================================================
# 数据提取常量
# =============================================================================

# 第三列拆分相关
COLUMN_3_SPLIT_SEPARATOR = " "  # 空格分隔
COLUMN_3_INSTITUTION_INDEX = -1  # 机构是最后一部分

# =============================================================================
# 默认值常量
# =============================================================================

# 默认空字符串
DEFAULT_EMPTY_STRING = ""

# 默认页码
DEFAULT_START_PAGE = 1

# =============================================================================
# 结果字典键名常量
# =============================================================================

# 处理结果字典键名
RESULT_KEY_THREAD_ID = "thread_id"
RESULT_KEY_TOTAL_PROCESSED = "total_processed"
RESULT_KEY_SUCCESS_COUNT = "success_count"
RESULT_KEY_ERROR_COUNT = "error_count"
RESULT_KEY_STATUS = "status"
RESULT_KEY_START_PAGE = "start_page"
RESULT_KEY_END_PAGE = "end_page"
RESULT_KEY_START_INDEX = "start_index"
RESULT_KEY_END_INDEX = "end_index"

# 结果状态值
RESULT_STATUS_COMPLETED = "completed"
