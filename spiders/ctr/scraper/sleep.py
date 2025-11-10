"""CHICTR 数据抓取休眠时间管理模块

提供休眠时间管理器，用于页面加载后的延迟。
"""

import time
from typing import Dict


class SleepManager:
    """休眠时间管理器

    用于管理页面加载后的延迟时间。
    """

    def __init__(self, page_load_delay: float = 1.0):
        """
        初始化休眠管理器

        Args:
            page_load_delay: 页面加载后延迟（秒），等待页面完全加载
        """
        self.page_load_delay = page_load_delay

    def sleep_after_page_load(self) -> None:
        """页面加载后的休眠"""
        time.sleep(self.page_load_delay)

    def reset_backoff(self) -> None:
        """重置退避计数器（兼容性方法，已不再使用）"""
        pass

    @classmethod
    def from_config(cls, config: Dict) -> "SleepManager":
        """从配置字典创建休眠管理器

        Args:
            config: 配置字典，包含以下可选键：
                - sleep_page_load_delay: 页面加载延迟（秒，默认 1.0）

        Returns:
            SleepManager 实例
        """
        return cls(
            page_load_delay=config.get("sleep_page_load_delay", 1.0),
        )
