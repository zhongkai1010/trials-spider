"""CDE 数据解析辅助函数模块

提供文件处理、数据库存储等辅助功能。
"""

import os
import sys
import shutil
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from common.file import delete_file, get_file_content, get_file_list

from spiders.cde.parser.core.parser import parse_from_html
from store import (
    create_database_connection,
    insert_or_replace_cde_trials_data,
)


# =============================================================================
# 文件处理相关工具函数
# =============================================================================


def get_html_files(parser_path: Path) -> Optional[List[Path]]:
    """
    获取 HTML 文件列表

    Args:
        parser_path: 解析目录路径

    Returns:
        Optional[List[Path]]: HTML 文件列表，如果出错返回 None
    """
    try:
        file_list = get_file_list(
            str(parser_path),
            pattern="*.html",
            recursive=False,
            only_files=True,
        )
        return file_list
    except (FileNotFoundError, NotADirectoryError) as e:
        from spiders.cde.parser.core.log import log_get_html_files_error

        log_get_html_files_error(str(e))
        return None


def sort_file_list(
    file_list: List[Path],
    sort_by: str = "name",
    sort_order: str = "asc",
) -> List[Path]:
    """
    对文件列表进行排序

    Args:
        file_list: 文件列表
        sort_by: 排序依据，可选值：mtime（修改时间）、size（文件大小）、name（文件名）
        sort_order: 排序顺序，可选值：asc（升序）、desc（降序）

    Returns:
        List[Path]: 排序后的文件列表
    """
    if not file_list:
        return file_list

    # 确定排序键函数
    if sort_by == "mtime":
        # 按修改时间排序
        def key_func_mtime(path: Path) -> float:
            try:
                return path.stat().st_mtime
            except (OSError, FileNotFoundError):
                return 0.0

        key_func = key_func_mtime
    elif sort_by == "size":
        # 按文件大小排序
        def key_func_size(path: Path) -> int:
            try:
                return path.stat().st_size
            except (OSError, FileNotFoundError):
                return 0

        key_func = key_func_size
    elif sort_by == "name":
        # 按文件名排序（不区分大小写）
        def key_func_name(path: Path) -> str:
            return path.name.lower()

        key_func = key_func_name
    else:
        # 未知排序方式，返回原列表
        from spiders.cde.parser.core.log import log_unknown_sort_method

        log_unknown_sort_method(sort_by)
        return file_list

    # 执行排序
    try:
        sorted_list = sorted(file_list, key=key_func, reverse=(sort_order == "desc"))
        return sorted_list
    except Exception as e:
        from spiders.cde.parser.core.log import log_sort_error

        log_sort_error(str(e))
        return file_list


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
                from spiders.cde.parser.core.log import log_save_file_error

                log_save_file_error(save_dir, error_msg)

        # 删除原始文件（如果配置要求删除）
        if delete_source_file:
            delete_file(str(file))
    except Exception:
        pass


def process_single_file(
    file: Path,
    database_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    use_wal_mode: bool = True,
) -> Tuple[bool, bool, str, Dict[str, float]]:
    """
    处理单个文件（读取、解析、写入数据库、删除文件）

    Args:
        file: HTML 文件路径
        database_path: 数据库文件路径（字符串）
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        Tuple[bool, bool, str, Dict[str, float]]: (是否成功, 是否跳过, 失败或跳过原因, 耗时统计字典)
        耗时统计字典包含: parse_time(解析耗时秒), db_time(数据库操作耗时秒), total_time(总耗时秒)
    """
    start_time = time.time()
    parse_time = 0.0
    db_time = 0.0

    try:
        # 步骤1: 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding="utf-8")

        # 步骤2: 解析 HTML 内容，提取结构化数据
        parse_start = time.time()
        parsed_data = parse_from_html(html_content)
        parse_time = time.time() - parse_start

        # 步骤3: 获取 registration_number（用作主键）
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            total_time = time.time() - start_time
            return (
                False,
                True,
                "缺少注册号",
                {
                    "parse_time": parse_time,
                    "db_time": 0.0,
                    "total_time": total_time,
                },
            )

        # 步骤4: 在进程中创建独立的数据库连接（支持多进程并发，使用统一的连接创建函数）
        db = create_database_connection(database_path, use_wal_mode)

        try:
            # 步骤5: 写入数据库（根据 registration_number 是否存在决定插入或更新）
            db_start = time.time()
            insert_or_replace_cde_trials_data(db, parsed_data)
            db_time = time.time() - db_start
        finally:
            # 步骤6: 关闭数据库连接
            db.close()

        # 步骤7: 处理文件删除/保留逻辑（会在删除前保存到 save_dir）
        handle_file_after_parsing(file, delete_source_file, save_dir)

        total_time = time.time() - start_time
        return (
            True,
            False,
            "",
            {
                "parse_time": parse_time,
                "db_time": db_time,
                "total_time": total_time,
            },
        )

    except Exception as e:
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        file_name = file.name if hasattr(file, "name") else str(file)
        from spiders.cde.parser.core.log import log_process_file_error

        log_process_file_error(file_name, error_msg)
        total_time = time.time() - start_time
        return (
            False,
            False,
            error_msg,
            {
                "parse_time": parse_time,
                "db_time": db_time,
                "total_time": total_time,
            },
        )
