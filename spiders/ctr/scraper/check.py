"""CHICTR 配置验证模块

提供配置参数的验证功能，确保配置参数的有效性。
"""

import os
import sys
from pathlib import Path
from typing import Dict, Tuple

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.file import get_full_path


def validate_scraper_params(
    config: Dict, default_ctr_dir: Path
) -> Tuple[bool, str, str]:
    """验证抓取任务配置参数并处理数据库路径

    Args:
        config: 配置字典，应包含 "scraper" 键，值为抓取任务配置字典：
            - start_page: 起始页数
            - end_page: 结束页数
            - max_workers: 线程处理最多个数
            - database_path: 数据库文件路径（可以是空字符串，将使用默认路径）
            - base_url: 基础URL
        default_ctr_dir: 默认的 ctr 目录路径（用于生成默认数据库路径）

    Returns:
        Tuple[bool, str, str]: (是否验证通过, 错误信息, 解析后的数据库路径字符串)
    """
    scraper_config = config.get("scraper", {})

    # 获取配置值
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)
    database_path_str = scraper_config.get("database_path", "")
    base_url = scraper_config.get("base_url", "")

    # 处理数据库路径：如果配置为空，使用默认路径
    if not database_path_str or not database_path_str.strip():
        database_path = default_ctr_dir / "database.db"
        database_path_str = str(database_path)
    else:
        database_path = get_full_path(database_path_str)
        database_path_str = str(database_path)

    # 验证 end_page > start_page
    if not isinstance(start_page, int) or not isinstance(end_page, int):
        return False, "start_page 和 end_page 必须是整数", ""

    if end_page <= start_page:
        return False, f"end_page ({end_page}) 必须大于 start_page ({start_page})", ""

    # 验证 max_workers > 0
    if not isinstance(max_workers, int):
        return False, "max_workers 必须是整数", ""

    if max_workers <= 0:
        return False, f"max_workers ({max_workers}) 必须大于 0", ""

    # 验证 database_path 不能为空（此时应该已经有值了）
    if not database_path_str or not database_path_str.strip():
        return False, "database_path 不能为空", ""

    # 验证 base_url 不能为空
    if not base_url or not str(base_url).strip():
        return False, "base_url 不能为空", ""

    return True, "", database_path_str
