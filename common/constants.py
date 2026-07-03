# 主配置相关常量
CONFIG_FILE = "config.ini"  # 应用配置文件名（位于 apps/<app>/ 目录）
CONFIG_MAIN_SECTION = "main"  # 主配置节点
CONFIG_MAIN_NAME = "name"  # 主配置名称
CONFIG_MAIN_PREFIX = "prefix"  # 应用前缀
CONFIG_MAIN_FALLBACK_NAME = "app"  # [main] name 缺省值

# 日志配置相关常量
LOG_SECTION = "log"  # 日志配置节点
LOG_LEVEL = "level"  # 日志级别
LOG_FILENAME = "log_filename"  # 日志文件名
LOG_CONSOLE = "console"  # 是否输出到控制台
LOG_FILE = "file"  # 是否输出到文件
LOG_DIR = "log_dir"  # 日志目录
LOG_ENCODING = "encoding"  # 日志文件编码
LOG_APPEND_MODE = "append_mode"  # 文件处理器是否使用追加模式。默认为 False（同日期覆盖）。
LOG_COLORIZE = "colorize"  # 控制台是否启用 markup 颜色，默认 true
LOG_CLEAR_ALL = "clear_all"  # 是否在恢复前清除所有现有的 handler。默认为 True。

# 任务结果相关常量
RESULT_TOTAL = "total"  # 总任务数
RESULT_INSERTED = "inserted"  # 成功处理数
RESULT_SKIPPED = "skipped"  # 跳过处理数
RESULT_ERROR = "error"  # 处理失败数
RESULT_OK = "ok"  # 成功处理数

# 任务配置相关常量
WORKER_NAME = "name"  # 任务名称
WORKER_ENABLED = "enabled"  # 是否启用
WORKER_LOG_FILENAME = "log_filename"  # 日志文件名
WORKER_THREAD_COUNT = "thread_count"  # 并发线程数
WORKER_SAVE_DIR = "save_dir"  # 文件保存目录
WORKER_STATUS_FILE = "status_file"  # 状态文件路径
WORKER_FILE_BATCH_SIZE = "file_batch_size"  # 文件批量保存条数
WORKER_DB_BATCH_SIZE = "db_batch_size"  # 数据库批量提交条数
WORKER_DOWNLOAD_PATH = "download_path"  # 下载文件目录
WORKER_COMPARE_PATH = "compare_path"  # 比较目录
WORKER_MERGE_DIR = "merge_dir"  # 合并目录
WORKER_TARGET_DIR = "target_dir"  # 目标目录
WORKER_MAX_PAGES = "max_pages"  # 最大页数
WORKER_MAX_REFRESH_RETRIES = "max_refresh_retries"  # 最大刷新重试次数

# 浏览器配置相关常量
BROWSER_SECTION = "browser"  # 浏览器配置节点
BROWSER_HEADLESS = "headless"  # 是否无头模式
BROWSER_SLOW_MO = "slow_mo"  # 浏览器慢速模式延迟（毫秒）
BROWSER_PAGE_TIMEOUT = "page_timeout"  # 页面加载超时时间
BROWSER_STEP_TIMEOUT = "step_timeout"  # Playwright 单步 watchdog 超时（秒）
BROWSER_VIEWPORT_WIDTH = "viewport_width"  # 视口宽度
BROWSER_VIEWPORT_HEIGHT = "viewport_height"  # 视口高度
BROWSER_LOCALE = "locale"  # 语言环境
BROWSER_TIMEZONE = "timezone"  # 时区
BROWSER_PERMISSIONS = "permissions"  # 权限列表（逗号分隔）
BROWSER_USER_AGENT = "user_agent"  # 用户代理
BROWSER_OS_PLATFORM = "os_platform"  # 操作系统平台（用于 UA / Client Hints）
BROWSER_VERSION = "browser_version"  # 浏览器版本（用于 UA / Client Hints）
BROWSER_HARDWARE_CONCURRENCY = "hardware_concurrency"  # 逻辑 CPU 核数
BROWSER_DEVICE_MEMORY_GB = "device_memory_gb"  # navigator.deviceMemory 档位（GB）
BROWSER_GEOLOCATION = "geolocation"  # 地理位置信息（JSON 字符串）
BROWSER_IGNORE_HTTPS_ERRORS = "ignore_https_errors"  # 是否忽略 HTTPS 证书错误（如证书过期）

# 数据库配置相关常量
DATABASE_SECTION = "database"  # 数据库配置节点
DATABASE_PATH = "database_path"  # SQLite 数据库文件路径
DATABASE_CREATE_IF_NOT_EXISTS = "create_if_not_exists"  # 数据库不存在时是否自动创建
DATABASE_USE_WAL_MODE = "use_wal_mode"  # 是否启用 WAL 模式
DATABASE_BUSY_TIMEOUT_MS = "busy_timeout_ms"  # 数据库锁定等待超时（毫秒）
DATABASE_DB_MAX_RETRIES = "db_max_retries"  # 数据库锁定重试次数
DATABASE_DB_RETRY_DELAY = "db_retry_delay"  # 数据库锁定重试间隔（秒）
