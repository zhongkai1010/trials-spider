"""CHICTR 数据抓取休眠时间管理模块

提供休眠时间管理器，支持指数退避和配置化。
用于优化固定休眠时间，根据实际情况动态调整休眠间隔。
"""

import time
from typing import Dict


class SleepManager:
    """休眠时间管理器，支持指数退避和配置化

    用于优化固定休眠时间，根据实际情况动态调整休眠间隔，
    支持指数退避策略，减少无效轮询，提高性能。
    """

    def __init__(
        self,
        base_interval: float = 0.5,
        max_interval: float = 5.0,
        backoff_factor: float = 1.5,
        page_load_delay: float = 1.0,
        tab_switch_delay: float = 0.5,
        error_retry_delay: float = 1.0,
    ):
        """
        初始化休眠管理器

        Args:
            base_interval: 基础休眠间隔（秒），用于监听循环的基础等待时间
            max_interval: 最大休眠间隔（秒），指数退避的最大值
            backoff_factor: 退避因子，每次失败后休眠时间乘以该因子
            page_load_delay: 页面加载后延迟（秒），等待页面完全加载
            tab_switch_delay: 标签页切换后延迟（秒），等待标签页切换完成
            error_retry_delay: 错误重试延迟（秒），发生错误后的初始等待时间
        """
        self.base_interval = base_interval
        self.max_interval = max_interval
        self.backoff_factor = backoff_factor
        self.page_load_delay = page_load_delay
        self.tab_switch_delay = tab_switch_delay
        self.error_retry_delay = error_retry_delay
        self._consecutive_failures = 0

    def sleep(self, duration: float | None = None) -> None:
        """基础休眠方法

        Args:
            duration: 休眠时长（秒），如果为 None 则使用基础间隔
        """
        if duration is None:
            duration = self.base_interval
        time.sleep(min(duration, self.max_interval))

    def sleep_with_backoff(self) -> None:
        """使用指数退避策略休眠（用于监听循环）

        连续失败时自动增加等待时间，减少无效轮询。
        计算公式：base_interval * (backoff_factor ^ consecutive_failures)
        """
        # 计算当前退避时间：base * (factor ^ failures)
        backoff_time = self.base_interval * (
            self.backoff_factor**self._consecutive_failures
        )
        actual_time = min(backoff_time, self.max_interval)
        time.sleep(actual_time)

    def sleep_after_page_load(self) -> None:
        """页面加载后的休眠"""
        time.sleep(self.page_load_delay)

    def sleep_after_tab_switch(self) -> None:
        """标签页切换后的休眠"""
        time.sleep(self.tab_switch_delay)

    def sleep_after_error(self) -> None:
        """错误后的休眠（使用退避策略）

        每次调用会增加失败计数，休眠时间会逐渐增加。
        """
        self._consecutive_failures += 1
        backoff_time = self.error_retry_delay * (
            self.backoff_factor ** min(self._consecutive_failures, 3)
        )
        actual_time = min(backoff_time, self.max_interval)
        time.sleep(actual_time)

    def reset_backoff(self) -> None:
        """重置退避计数器（成功时调用）

        当操作成功时调用此方法，重置连续失败计数。
        """
        self._consecutive_failures = 0

    @classmethod
    def from_config(cls, config: Dict) -> "SleepManager":
        """从配置字典创建休眠管理器

        Args:
            config: 配置字典，包含以下可选键：
                - sleep_base_interval: 基础休眠间隔（秒，默认 0.5）
                - sleep_max_interval: 最大休眠间隔（秒，默认 5.0）
                - sleep_backoff_factor: 退避因子（默认 1.5）
                - sleep_page_load_delay: 页面加载延迟（秒，默认 1.0）
                - sleep_tab_switch_delay: 标签页切换延迟（秒，默认 0.5）
                - sleep_error_retry_delay: 错误重试延迟（秒，默认 1.0）

        Returns:
            SleepManager 实例
        """
        return cls(
            base_interval=config.get("sleep_base_interval", 0.5),
            max_interval=config.get("sleep_max_interval", 5.0),
            backoff_factor=config.get("sleep_backoff_factor", 1.5),
            page_load_delay=config.get("sleep_page_load_delay", 1.0),
            tab_switch_delay=config.get("sleep_tab_switch_delay", 0.5),
            error_retry_delay=config.get("sleep_error_retry_delay", 1.0),
        )

