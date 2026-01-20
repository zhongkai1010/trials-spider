"""CDE 模块类型定义"""

from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class RetryPolicy:
    """分层重试与退避策略"""

    network_max_retries: int
    page_load_max_retries: int
    element_max_retries: int
    circuit_breaker_threshold: int
    base_delay_sec: float
    max_delay_sec: float


@dataclass
class ScraperConfig:
    """抓取任务公共配置"""

    browser_config: Dict[str, Any]
    url: str
    thread_count: int
    save_dir: str
    browser_pool_size: int
    retry_policy: RetryPolicy
