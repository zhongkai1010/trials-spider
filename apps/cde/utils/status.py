"""CDE 更新状态文件工具模块

提供状态文件的读写功能，用于记录滚动更新和数据归档的进度。
"""

import json
import logging
from pathlib import Path
from typing import Optional


def read_status_value(
    status_file: Path,
    key: str,
    logger: logging.Logger,
    desc: str,
) -> Optional[int]:
    """通用状态读取函数：从 JSON 中读取指定字段的整数值。"""
    try:
        if not status_file.exists():
            logger.info("  状态文件不存在: %s", status_file)
            return None

        with open(status_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        value = data.get(key)
        if value is not None:
            logger.info("  读取状态文件成功，%s: %d", desc, value)
            return int(value)

        logger.warning("  状态文件中缺少 %s 字段(%s)", desc, key)
        return None
    except (json.JSONDecodeError, ValueError, OSError) as e:
        logger.error("  读取状态文件失败: %s", e, exc_info=True)
        return None


def write_status_value(
    status_file: Path,
    key: str,
    value: int,
    logger: logging.Logger,
    desc: str,
) -> bool:
    """通用状态写入函数：仅更新指定字段，保留 JSON 中的其他内容。"""
    try:
        # 确保目录存在
        status_file.parent.mkdir(parents=True, exist_ok=True)

        # 读取原有内容（如果存在），以便保留其他字段
        data = {}
        if status_file.exists():
            try:
                with open(status_file, "r", encoding="utf-8") as f:
                    data = json.load(f) or {}
                if not isinstance(data, dict):
                    # 非字典结构时，重置为字典
                    data = {}
            except (json.JSONDecodeError, ValueError, OSError) as e:
                logger.warning("  读取现有状态文件失败，将重写文件: %s", e)
                data = {}

        # 更新指定字段
        data[key] = value

        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("  写入状态文件成功，%s: %d", desc, value)
        return True
    except (OSError, ValueError) as e:
        logger.error("  写入状态文件失败: %s", e, exc_info=True)
        return False
