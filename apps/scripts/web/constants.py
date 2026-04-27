"""web 同步脚本共享常量。"""

from __future__ import annotations

from pathlib import Path

# 数据库路径（与 .cursor/mcp.json 保持一致）
# CDE 爬虫库
DB_PATH_SPIDER_CDE = Path("D:/projects/trials-spider/data/spider-cde.db")
# CTR 爬虫库
DB_PATH_SPIDER_CTR = Path("D:/projects/trials-spider/data/spider-ctr.db")
# CFDI 爬虫库
DB_PATH_SPIDER_CFDI = Path("D:/projects/trials-spider/data/spider-cfdi.db")
# 临床试验爬虫库
DB_PATH_TRIALS_SPIDER = Path("D:/projects/trials-spider/data/trials-spider.db")
# 区域爬虫库
DB_PATH_SPIDER_REGION = Path("D:/projects/trials-spider/data/spider-region.db")
# NMPA 爬虫库
DB_PATH_SPIDER_NMPA = Path("D:/projects/trials-spider/data/spider-nmpa.db")
# 网站数据库
DB_PATH_WEB_APP = Path("D:/projects/trials-web-api/app.db")
