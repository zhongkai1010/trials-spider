"""
任务处理模块

提供文件范围处理函数，用于多进程并发执行。
"""

import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Any, List, Optional, Tuple

from utils.constants import FILE_ENCODING, ProcessResult

# 将项目根目录加入 sys.path，便于导入 common 包
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.file import delete_file, get_file_content  # type: ignore
from common.sqlite import SQLiteClient  # type: ignore

from utils.database import (
    create_database_connection,
    insert_or_replace_cde_trials_data,
)
from utils.html import parse_from_html


def handle_file_after_parsing(
    file: Path,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    logger: Optional[Any] = None,
) -> None:
    """
    处理解析后的文件（保存到 save_dir，然后删除或保留）

    Args:
        file: 原始 HTML 文件路径
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）
        logger: 可选的日志对象，用于记录错误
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
                if logger:
                    logger.warning(f"保存文件失败: {file} -> {save_dir}, 错误: {e}")

        # 删除原始文件（如果配置要求删除）
        if delete_source_file:
            try:
                delete_file(str(file))
            except Exception as e:
                if logger:
                    logger.warning(f"删除文件失败: {file}, 错误: {e}")
    except Exception as e:
        if logger:
            logger.warning(f"处理文件失败: {file}, 错误: {e}")


def process_single_file(
    file: Path,
    database_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    use_wal_mode: bool = True,
    db: Optional[SQLiteClient] = None,
) -> Tuple[bool, bool, str]:
    """
    处理单个文件（读取、解析、写入数据库、删除文件）

    Args:
        file: HTML 文件路径
        database_path: 数据库文件路径（字符串），当 db 为 None 时使用
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式，当 db 为 None 时使用
        db: 可选的数据库连接对象。如果提供，将复用此连接；如果不提供，将创建新连接

    Returns:
        Tuple[bool, bool, str]: (是否成功, 是否跳过, 失败或跳过原因)
    """
    # 标记是否需要关闭数据库连接（只有自己创建的连接才需要关闭）
    should_close_db = False

    try:
        # 步骤1: 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding=FILE_ENCODING)

        # 步骤2: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content)

        # 步骤3: 获取 registration_number（用作主键）
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            return (False, True, "缺少注册号")

        # 步骤4: 获取或创建数据库连接
        # 如果提供了 db 参数，复用现有连接；否则创建新连接
        if db is None:
            db = create_database_connection(database_path, use_wal_mode)
            should_close_db = True

        # 步骤5: 写入数据库（根据 registration_number 是否存在决定插入或更新）
        insert_or_replace_cde_trials_data(db, parsed_data)

        # 步骤6: 处理文件删除/保留逻辑（会在删除前保存到 save_dir）
        # 注意：在进程环境中，logger 可能不可用，所以不传递 logger
        handle_file_after_parsing(file, delete_source_file, save_dir)

        return (True, False, "")

    except (ValueError, OSError, FileNotFoundError, PermissionError) as e:
        # 明确的异常类型：文件相关错误
        error_msg = str(e)
        return (False, False, error_msg)
    except Exception as e:
        # 其他未知异常
        error_msg = repr(e)
        return (False, False, error_msg)
    finally:
        # 步骤7: 如果创建了新连接，则关闭它；如果复用现有连接，则不关闭
        if should_close_db and db is not None:
            db.close()


def process_files_range(
    file_list: List[str],
    start_index: int,
    end_index: int,
    process_id: int,
    database_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    use_wal_mode: bool = True,
    progress_queue: Optional[Any] = None,
    logger: Optional[logging.Logger] = None,
) -> ProcessResult:
    """
    处理指定范围内的文件列表

    此函数用于多进程并发处理文件，每个进程处理一个文件范围。

    执行流程：
    1. 转换路径字符串为 Path 对象
    2. 初始化成功和失败计数器
    3. 创建数据库连接（进程级别复用）
    4. 循环处理指定范围内的每个文件
    5. 关闭数据库连接
    6. 构建并返回处理结果

    Args:
        file_list: 文件路径列表（字符串列表）
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        process_id: 进程ID
        database_path: 数据库文件路径
        delete_source_file: 是否删除源文件
        save_dir: 保存目录（可选）
        use_wal_mode: 是否启用 WAL 模式
        progress_queue: 可选的进度队列，用于通知主进程更新进度条
        logger: 可选的日志对象，用于记录执行过程

    Returns:
        dict: 处理结果字典，包含：
            - thread_id: 进程ID
            - start_index: 起始索引
            - end_index: 结束索引
            - success_count: 成功处理数量
            - error_count: 失败处理数量
            - total_processed: 总处理数量
    """
    # 如果没有提供 logger，创建一个默认的
    if logger is None:
        logger = logging.getLogger(__name__)

    logger.info(
        "进程 %d - 步骤1开始: 转换路径字符串为 Path 对象，范围: %d - %d",
        process_id,
        start_index,
        end_index,
    )
    # 步骤1: 转换路径字符串为 Path 对象（支持多进程序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    logger.debug(
        "进程 %d - 步骤1完成: 路径转换完成，共 %d 个文件",
        process_id,
        len(file_list_paths),
    )

    # 步骤2: 初始化成功和失败计数器
    logger.debug("进程 %d - 步骤2开始: 初始化成功和失败计数器", process_id)
    success_count = 0
    error_count = 0
    logger.debug("进程 %d - 步骤2完成: 计数器初始化完成", process_id)

    # 步骤3: 在进程级别创建一次数据库连接，供该进程处理的所有文件复用
    logger.info("进程 %d - 步骤3开始: 创建数据库连接（进程级别复用）", process_id)
    # 这样可以避免每个文件都创建和关闭连接的开销，提高性能
    db = create_database_connection(database_path, use_wal_mode)
    logger.info("进程 %d - 步骤3完成: 数据库连接创建成功", process_id)

    try:
        # 步骤4: 循环处理指定索引范围内的每个文件（从 start_index 到 end_index）
        logger.info(
            "进程 %d - 步骤4开始: 开始循环处理文件，范围: %d - %d",
            process_id,
            start_index,
            end_index,
        )
        for i in range(start_index, end_index + 1):
            # 步骤4.1: 检查索引是否超出文件列表长度（防止越界）
            if i >= len(file_list_paths):
                break

            # 步骤4.2: 获取当前要处理的文件路径
            file = file_list_paths[i]

            try:
                # 步骤4.3: 调用辅助函数处理单个文件（读取、解析、写入数据库、删除文件）
                # 传入 db 参数以复用数据库连接
                success, skipped, message = process_single_file(
                    file,
                    database_path,
                    delete_source_file,
                    save_dir,
                    use_wal_mode,
                    db=db,
                )

                # 步骤4.4: 根据处理结果更新计数器（跳过也算错误，成功则增加成功计数）
                if skipped:
                    error_count += 1
                elif success:
                    success_count += 1
                else:
                    error_count += 1

                # 步骤4.5: 如果提供了进度队列，发送进度更新信号（每个文件处理完就更新）
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)  # 发送更新信号，表示处理了1个文件
                    except Exception:
                        pass  # 忽略队列操作异常，避免影响主流程
            except Exception:
                # 步骤4.6: 捕获处理文件的异常，增加失败计数
                error_count += 1
                # 即使出错，也发送进度更新信号
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Exception:
                        pass
        logger.info(
            "进程 %d - 步骤4完成: 文件循环处理完成，已处理 %d 个文件（成功: %d, 失败: %d）",
            process_id,
            success_count + error_count,
            success_count,
            error_count,
        )
    finally:
        # 步骤5: 关闭数据库连接
        logger.debug("进程 %d - 步骤5开始: 关闭数据库连接", process_id)
        db.close()
        logger.debug("进程 %d - 步骤5完成: 数据库连接已关闭", process_id)

    # 步骤6: 构建处理结果字典，包含进程ID、索引范围、处理统计等信息
    logger.debug("进程 %d - 步骤6开始: 构建处理结果字典", process_id)
    result: ProcessResult = {
        "thread_id": process_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }
    logger.info(
        "进程 %d - 步骤6完成: 处理结果构建完成，总处理: %d, 成功: %d, 失败: %d",
        process_id,
        result["total_processed"],
        result["success_count"],
        result["error_count"],
    )

    # 步骤7: 返回处理结果字典
    return result
