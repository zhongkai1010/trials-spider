"""WorkerConfig - Worker 配置类

提供集中式配置管理，使用 Pydantic 模型进行校验。

所有 Worker 共享的配置项在此定义，避免配置分散。
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class WorkerConfig:
    """Worker 基础配置类
    
    所有 Worker 共享的配置项，子类可扩展额外字段。
    """
    
    # 数据库配置
    database_path: str = ""
    
    # 浏览器配置
    target_url: str = ""
    headless: bool = True
    slow_mo: int = 0
    page_timeout: int = 600000
    max_browser_restarts: int = 5
    
    # 请求配置
    request_timeout: int = 30
    retry_count: int = 3
    
    # 并发配置
    thread_count: int = 1
    batch_size: int = 50
    
    # 日志配置
    log_level: str = "INFO"
    log_dir: str = ""
    
    # 其他配置
    name: str = "worker"
    enabled: bool = True
    
    def validate(self) -> bool:
        """校验配置是否有效
        
        Returns:
            True 表示配置有效，False 表示无效
        """
        # 检查必填项
        if not self.target_url.strip():
            return False
        if not self.database_path.strip():
            return False
        return True
    
    @classmethod
    def from_dict(cls, data: dict) -> "WorkerConfig":
        """从字典创建配置对象
        
        Args:
            data: 配置字典
        
        Returns:
            WorkerConfig 实例
        """
        return cls(**data)
