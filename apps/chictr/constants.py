"""ChiCTR 应用常量：详情页 URL、参数、文件扩展、页面加载状态等。"""

from __future__ import annotations

import re

# 详情页基础 URL，参数 proj=trial_id
PROJ_BASE_URL: str = "https://www.chictr.org.cn/showproj.html"
PARAM_PROJ: str = "proj"

# 列表页基础 URL（页码参数 ?page=1）
SEARCH_PROJ_BASE_URL: str = "https://www.chictr.org.cn/searchproj.html"

# 下载保存文件扩展
FILE_EXT_HTML: str = ".html"

# 保存前去掉 script 标签的正则（减小体积）
SCRIPT_TAG_PATTERN: re.Pattern[str] = re.compile(
    r"<script\b[^>]*>.*?</script>",
    re.IGNORECASE | re.DOTALL,
)

# 页面加载：goto 时先等 domcontentloaded，再 wait_for_load_state
WAIT_UNTIL_DOMCONTENTLOADED: str = "domcontentloaded"
LOAD_STATE_NETWORKIDLE: str = "networkidle"

# 详情页"试验不存在"时页面可能包含的文本，用于 status_check 判断 delete_status=2
PROJ_NOT_FOUND_MARKERS: tuple = ("没有找到", "未找到", "不存在", "无此项目")

# 历史版本列表页"无符合条件的历史版本"标记，用于 change_scraper 跳过空结果
NO_DATA_TEXT: str = "没有查询到任何符合条件的历史版本。"

# searchproj 列表页"无符合条件公开项目"标记，用于 status_check 判断 delete_status=2
NOT_FOUND_MARKER: str = "没有查询到任何符合条件的公开项目。"

# delete_status 取值：1=试验存在，2=试验不存在
DELETE_STATUS_EXISTS: int = 1
DELETE_STATUS_NOT_FOUND: int = 2

# 历史版本表格中版本时间字段的日期提取正则
VERSION_DATE_PATTERN: re.Pattern[str] = re.compile(r"(\d{4}-\d{2}-\d{2})")
