"""CHICTR 数据解析任务处理模块

提供进程级别的文件处理逻辑，包括文件解析、数据库存储等功能。
"""

import os
import sys
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# TODO #1: sys.path重复插入 - 统一在入口文件处理，或使用相对导入
# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.file import get_file_content, delete_file  # type: ignore
from common.sqlite import SQLiteClient  # type: ignore

from utils.html import parse_from_html
from utils.database import (
    initialize_database,
    insert_or_replace_ctr_trials_details,
    update_ctr_trials_details_is_parsed,
)
from utils.log import (
    format_file_process_error,
    format_file_process_failed,
    format_file_process_skipped,
    format_file_process_success,
    format_file_save_error,
    format_file_process_error_simple,
    format_data_insert_success,
    format_data_update_success,
    format_data_write_error,
)


# TODO #3: 函数参数过多 - 封装为配置对象或使用**kwargs配合类型检查
def process_single_file(
    file: Path,
    database_path: str,
    delete_source_file: bool,
    save_path: Optional[str] = None,
    use_wal_mode: bool = True,
    db: Optional[SQLiteClient] = None,  # TODO #5: 数据库连接复用不足 - 考虑连接池
) -> Tuple[bool, bool]:
    """
    处理单个文件（读取、解析、写入数据库、复制文件、删除文件）

    Args:
        file: HTML 文件路径
        database_path: 数据库文件路径（字符串），如果提供了 db 参数则忽略
        delete_source_file: 是否删除原始文件
        save_path: 保存目录（如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式
        db: 可选的数据库连接（如果提供则复用，否则创建新连接）

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    logger = logging.getLogger(__name__)
    should_close_db = False
    try:
        # 步骤1: 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding="utf-8")

        # 步骤2: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content)

        # 步骤3: 获取 registration_number（用作主键）
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            return False, True  # 失败，但跳过（没有注册号）

        # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
        # 步骤4: 使用传入的连接或创建新连接（优化点 #3：连接复用）
        if db is None:
            db = initialize_database(database_path, use_wal_mode)
            should_close_db = True

        try:
            # 步骤5: 写入数据库（根据 registration_number 是否存在决定插入或更新）
            # 注意：insert_or_replace_ctr_trials_details 会自动设置 is_parsed = 1
            is_inserted = insert_or_replace_ctr_trials_details(db, parsed_data)
            if is_inserted:
                logger.info(format_data_insert_success(registration_number))
            else:
                logger.info(format_data_update_success(registration_number))
        except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型（SQLite相关异常）
            # 捕获数据库写入异常，记录错误日志并重新抛出
            error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
            logger.error(format_data_write_error(registration_number, error_msg))
            raise
        finally:
            # 只有自己创建的连接才关闭（优化点 #3：连接复用）
            if should_close_db and db:
                db.close()

        # 步骤8: 如果提供了 save_path，先保存文件到指定目录
        if save_path:
            try:
                save_path_obj = Path(save_path)
                # 确保保存目录存在
                save_path_obj.mkdir(parents=True, exist_ok=True)
                # 复制文件到保存目录
                dest_file = save_path_obj / file.name
                shutil.copy2(file, dest_file)
            except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型（IOError, PermissionError等）
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                logger.error(format_file_save_error(save_path, error_msg))
                # 保存失败不影响后续删除操作

        # 步骤9: 处理文件删除/保留逻辑（如果配置要求删除）
        if delete_source_file:
            try:
                delete_file(str(file))
            except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型（FileNotFoundError, PermissionError等）
                # 忽略删除错误，继续执行
                pass

        return True, False  # 成功

    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        file_name = file.name if hasattr(file, "name") else str(file)
        logger.error(format_file_process_error_simple(file_name, error_msg))
        return False, False  # 失败


# TODO #3: 函数参数过多 - 封装为配置对象或使用**kwargs配合类型检查
def process_files_range(
    file_list: List,  # TODO #18: 类型提示不完整 - 补充完整类型提示（List[str]或List[Path]）
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    delete_source_file: bool,
    save_path: Optional[str] = None,
    use_wal_mode: bool = True,
    progress_queue=None,  # TODO #18: 类型提示不完整
) -> Dict:  # TODO #18: 类型提示不完整
    """
    处理指定范围的文件

    Args:
        file_list: 所有文件的列表
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        thread_id: 线程ID
        database_path: 数据库文件路径（字符串）
        delete_source_file: 是否删除原始文件
        save_path: 保存目录如果提供，则在删除前先保存文件到此目录）
        use_wal_mode: 是否启用 WAL 模式
        progress_queue: 进度队列（可选），用于更新进度条

    Returns:
        dict: 处理结果
    """
    logger = logging.getLogger(__name__)

    # 步骤1: 转换路径字符串为 Path 对象（支持多进程序列化，因为进程间传递需要序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]

    # 步骤2: 初始化成功和失败计数器
    success_count = 0
    error_count = 0

    # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
    # TODO #5: 数据库连接复用不足 - 考虑连接池或优化批量操作大小
    # 步骤3: 创建数据库连接（用于更新 is_parsed 字段，整个进程生命周期内复用）
    db = initialize_database(database_path, use_wal_mode)

    try:
        # 步骤4: 循环处理指定索引范围内的每个文件（从 start_index 到 end_index）
        for i in range(start_index, end_index + 1):
            # 步骤5: 检查索引是否超出文件列表长度（防止越界）
            if i >= len(file_list_paths):
                break

            # 步骤6: 获取当前要处理的文件路径
            file = file_list_paths[i]
            file_name = file.name if hasattr(file, "name") else str(file)

            # 从文件名提取 registration_number（文件名格式通常是 {registration_number}.html）
            registration_number = None
            if file_name.endswith(".html"):
                registration_number = file_name[:-5]  # 移除 .html 后缀

            try:
                # 步骤7: 调用辅助函数处理单个文件（读取、解析、写入数据库、复制文件、删除文件）
                # 优化点 #3：复用数据库连接，避免每个文件都创建新连接
                success, skipped = process_single_file(
                    file,
                    database_path,
                    delete_source_file,
                    save_path,
                    use_wal_mode,
                    db=db,  # 传入复用的连接
                )
                # 步骤8: 根据处理结果更新计数器并记录日志（跳过也算错误，成功则增加成功计数）
                if skipped:
                    error_count += 1
                    logger.warning(format_file_process_skipped(thread_id, file_name))
                elif success:
                    success_count += 1
                    logger.info(format_file_process_success(thread_id, file_name))
                    # 步骤9: 解析成功，更新 is_parsed 字段为 1
                    if registration_number:
                        try:
                            update_ctr_trials_details_is_parsed(
                                db, registration_number, is_parsed=1
                            )
                        except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                            # 更新字段失败不影响主流程，只记录警告
                            logger.warning(
                                f"线程 {thread_id} 更新 is_parsed 字段失败：注册号={registration_number}, 错误={e}"
                            )
                else:
                    error_count += 1
                    logger.error(format_file_process_failed(thread_id, file_name))

                # 更新进度条（如果提供了进度队列）
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                        pass
            except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                # 步骤10: 捕获处理文件的异常，记录错误日志并增加失败计数
                error_count += 1
                error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
                file_name = file.name if hasattr(file, "name") else str(file)
                logger.error(format_file_process_error(thread_id, file_name, error_msg))
                # 更新进度条（即使失败也要更新）
                if progress_queue is not None:
                    try:
                        progress_queue.put(1)
                    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
                        pass
    finally:
        # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
        # 步骤11: 关闭数据库连接（确保资源释放）
        # 优化点 #3：确保连接正确关闭，避免资源泄漏，连接在整个进程生命周期内复用
        try:
            if db:
                db.close()
        except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
            logger.warning(f"线程 {thread_id} 关闭数据库连接时出错: {e}")

    # 步骤12: 构建处理结果字典，包含线程ID、索引范围、处理统计等信息
    result = {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }

    # 步骤13: 返回处理结果字典
    return result
