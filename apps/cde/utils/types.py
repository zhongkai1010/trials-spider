"""CDE 模块类型定义"""

from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class ScraperConfig:
    """抓取任务公共配置"""

    browser_config: Dict[str, Any]
    url: str
    thread_count: int
    save_dir: str
