"""ChiCTR 应用常量：详情页 URL、参数、文件扩展、页面加载状态等。"""

from __future__ import annotations

import re

# 详情页基础 URL，参数 proj=trial_id
PROJ_BASE_URL: str = "https://www.chictr.org.cn/showproj.html"
PARAM_PROJ: str = "proj"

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

# 详情页“试验不存在”时页面可能包含的文本，用于 status_check 判断 delete_status=2
PROJ_NOT_FOUND_MARKERS: tuple = ("没有找到", "未找到", "不存在", "无此项目")
