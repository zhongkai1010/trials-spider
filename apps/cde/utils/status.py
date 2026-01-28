"""CDE 更新状态文件工具模块

提供状态文件的读写功能，用于记录滚动更新和数据归档的进度。
"""

import json
import logging
from pathlib import Path
from typing import Optional


def read_update_status(status_file: Path, logger: logging.Logger) -> Optional[int]:
    """读取更新状态文件，获取最后更新的记录个数

    Args:
        status_file: 状态文件路径
        logger: 日志对象

    Returns:
        最后更新的记录个数，如果文件不存在或读取失败返回 None
    """
    try:
        if not status_file.exists():
            logger.info("  状态文件不存在: %s", status_file)
            return None

        with open(status_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            last_updated_count = data.get("last_updated_count")
            if last_updated_count is not None:
                logger.info("  读取状态文件成功，最后更新的个数: %d", last_updated_count)
                return int(last_updated_count)
            else:
                logger.warning("  状态文件中缺少 last_updated_count 字段")
                return None
    except (json.JSONDecodeError, ValueError, OSError) as e:
        logger.error("  读取状态文件失败: %s", e, exc_info=True)
        return None


def write_update_status(
    status_file: Path, last_updated_count: int, logger: logging.Logger
) -> bool:
    """写入更新状态文件，更新最后更新的记录个数

    Args:
        status_file: 状态文件路径
        last_updated_count: 最后更新的记录个数
        logger: 日志对象

    Returns:
        是否写入成功
    """
    try:
        # 确保目录存在
        status_file.parent.mkdir(parents=True, exist_ok=True)

        data = {"last_updated_count": last_updated_count}
        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("  写入状态文件成功，最后更新的个数: %d", last_updated_count)
        return True
    except (OSError, ValueError) as e:
        logger.error("  写入状态文件失败: %s", e, exc_info=True)
        return False


def read_archive_status(status_file: Path, logger: logging.Logger) -> Optional[int]:
    """读取归档状态文件，获取最后归档的记录个数

    Args:
        status_file: 状态文件路径
        logger: 日志对象

    Returns:
        最后归档的记录个数，如果文件不存在或读取失败返回 None
    """
    try:
        if not status_file.exists():
            logger.info("  状态文件不存在: %s", status_file)
            return None

        with open(status_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            last_archived_count = data.get("last_archived_count")
            if last_archived_count is not None:
                logger.info("  读取状态文件成功，最后归档的个数: %d", last_archived_count)
                return int(last_archived_count)
            else:
                logger.warning("  状态文件中缺少 last_archived_count 字段")
                return None
    except (json.JSONDecodeError, ValueError, OSError) as e:
        logger.error("  读取状态文件失败: %s", e, exc_info=True)
        return None


def write_archive_status(
    status_file: Path, last_archived_count: int, logger: logging.Logger
) -> bool:
    """写入归档状态文件，更新最后归档的记录个数

    Args:
        status_file: 状态文件路径
        last_archived_count: 最后归档的记录个数
        logger: 日志对象

    Returns:
        是否写入成功
    """
    try:
        # 确保目录存在
        status_file.parent.mkdir(parents=True, exist_ok=True)

        data = {"last_archived_count": last_archived_count}
        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("  写入状态文件成功，最后归档的个数: %d", last_archived_count)
        return True
    except (OSError, ValueError) as e:
        logger.error("  写入状态文件失败: %s", e, exc_info=True)
        return False
