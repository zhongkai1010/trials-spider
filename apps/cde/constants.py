"""CDE 应用公共常量定义.

集中管理 CDE 网站公共常量，避免在各 Worker 和 utils 中散落硬编码。
各 Worker 特有的常量仍保留在各自 run.py 中。
"""

# CDE 官网根地址（各 Worker 的 target_url 均以此为前缀）
CDE_BASE_URL = "https://www.cde.org.cn"

# 列表接口返回数据节点键名
API_RESPONSE_INNER_KEY = "data"
API_RESPONSE_LIST_KEY = "records"
