"""CDE 数据解析辅助函数模块

提供文件处理、数据库存储等辅助功能。
"""

import os
import sys
import shutil
from pathlib import Path
from typing import Dict, Optional, Tuple

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.file import delete_file, get_file_content

from spiders.cde.parser.parser import parse_from_html
from spiders.cde.store import (
    create_database_connection,
    insert_or_replace_clinical_trials_data,
)

logger = logging.getLogger(__name__)


def handle_file_after_parsing(
    file: Path,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
) -> None:
    """
    处理解析后的文件（保存到 save_dir，然后删除或保留）

    Args:
        file: 原始 HTML 文件路径
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）
    """
    try:
        # 如果提供了 save_dir，先保存文件
        if save_dir:
            try:
                save_path = Path(save_dir)
                # 确保保存目录存在
                save_path.mkdir(parents=True, exist_ok=True)
                # 复制文件到保存目录
                dest_file = save_path / file.name
                shutil.copy2(file, dest_file)
            except Exception as e:
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                logger.error(f"保存文件到 {save_dir} 时出错: {error_msg}")
                # 保存失败不影响后续删除操作

        # 删除原始文件（如果配置要求删除）
        if delete_source_file:
            delete_file(str(file))
    except Exception:
        # 忽略删除错误，继续执行
        pass


def process_single_file(
    file: Path,
    database_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    use_wal_mode: bool = True,
) -> Tuple[bool, bool]:
    """
    处理单个文件（读取、解析、写入数据库、删除文件）

    Args:
        file: HTML 文件路径
        database_path: 数据库文件路径（字符串）
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    try:
        # 步骤1: 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding="utf-8")

        # 步骤2: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content)

        # 步骤3: 获取 registration_number（用作主键）
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            return False, True  # 失败，但跳过（没有注册号）

        # 步骤4: 在进程中创建独立的数据库连接（支持多进程并发，使用统一的连接创建函数）
        db = create_database_connection(database_path, use_wal_mode)

        try:
            # 步骤5: 写入数据库（根据 registration_number 是否存在决定插入或更新）
            insert_or_replace_clinical_trials_data(db, parsed_data)
        finally:
            # 步骤6: 关闭数据库连接
            db.close()

        # 步骤7: 处理文件删除/保留逻辑（会在删除前保存到 save_dir）
        handle_file_after_parsing(file, delete_source_file, save_dir)

        return True, False  # 成功

    except Exception as e:
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        file_name = file.name if hasattr(file, "name") else str(file)
        logger.error(f"处理文件 {file_name} 时出错: {error_msg}")
        return False, False  # 失败
