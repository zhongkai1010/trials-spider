"""CDE 模块类型定义"""

from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class ScraperConfig:
    """抓取任务公共配置"""

    name: str
    browser_config: Dict[str, Any]
    url: str
    thread_count: int
    save_dir: str
    max_pages: int = -1  # -1: 动态获取总页数；>0: 直接使用该值
    file_batch_size: int = 100  # 单任务文件批量保存条数
    status_file: str | None = None  # 状态文件路径，用于记录滚动更新相关统计
