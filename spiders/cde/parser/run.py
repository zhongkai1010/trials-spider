"""运行数据解析任务模块"""

import logging
import os
import shutil
import sys
from multiprocessing import cpu_count
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import orjson

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.file import (
    delete_file,
    get_file_content,
    get_file_list,
    get_full_path,
)
from common.log import setup_logger_from_config
from common.thread import calculate_thread_tasks, run_process_pool_tasks

from spiders.cde.parser.parser import parse_from_html

# 创建 logger（将在 run 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def initialize_paths(
    parser_dir: str, output_dir: str, save_dir: Optional[str] = None
) -> Tuple[Optional[Path], Optional[Path], Optional[str]]:
    """
    初始化路径（配置已在程序启动时验证）

    Args:
        parser_dir: 解析文件读取目录
        output_dir: 输出目录（JSON 文件保存目录）
        save_dir: 解析结果保存目录（可选，用于保存原始 HTML 文件）

    Returns:
        Tuple[Optional[Path], Optional[Path], Optional[str]]:
        (parser_path, output_path, save_dir)，如果出错返回 None
    """
    # 获取解析目录的完整路径
    try:
        parser_path = get_full_path(parser_dir)
    except ValueError as e:
        logger.error(f"路径错误: {e}")
        return None, None, None

    # 获取输出目录的完整路径
    try:
        output_path = get_full_path(output_dir)
        # 确保输出目录存在
        output_path.mkdir(parents=True, exist_ok=True)
    except ValueError as e:
        logger.error(f"输出目录路径错误: {e}")
        return None, None, None

    # 如果提供了 save_dir，转换为绝对路径
    save_dir_str = None
    if save_dir:
        try:
            save_dir_path = get_full_path(save_dir)
            save_dir_str = str(save_dir_path)
        except ValueError as e:
            logger.error(f"保存目录路径错误: {e}")
            save_dir_str = None

    return parser_path, output_path, save_dir_str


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
        logger.error(f"错误: {e}")
        return None


def save_json_file(data: Dict, output_path: Path, registration_number: str) -> bool:
    """
    保存解析结果为 JSON 文件

    Args:
        data: 解析后的数据字典
        output_path: 输出目录路径
        registration_number: 注册号（用作文件名）

    Returns:
        bool: 是否保存成功
    """
    try:
        json_filename = f"{registration_number}.json"
        json_filepath = output_path / json_filename

        # 使用 orjson 写入 JSON 文件，使用大缓冲区提升性能
        with open(json_filepath, "wb", buffering=1 << 20) as f:
            json_bytes = orjson.dumps(data)
            f.write(json_bytes)

        return True
    except Exception as e:
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        logger.error(f"保存 JSON 文件时出错: {error_msg}")
        return False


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
    output_path: Path,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
) -> Tuple[bool, bool]:
    """
    处理单个文件（读取、解析、保存JSON、删除文件）

    Args:
        file: HTML 文件路径
        output_path: 输出目录路径
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    try:
        # 读取 HTML 文件内容
        html_content = get_file_content(str(file), encoding="utf-8")

        # 解析 HTML 内容
        parsed_data = parse_from_html(html_content)

        # 获取 registration_number 作为文件名
        registration_number = parsed_data.get("registration_number", "")
        if not registration_number:
            return False, True  # 失败，但跳过

        # 保存 JSON 文件
        if not save_json_file(parsed_data, output_path, registration_number):
            return False, False  # 失败

        # 处理文件删除/保留逻辑（会在删除前保存到 save_dir）
        handle_file_after_parsing(file, delete_source_file, save_dir)

        return True, False  # 成功

    except Exception as e:
        error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
        file_name = file.name if hasattr(file, "name") else str(file)
        logger.error(f"处理文件 {file_name} 时出错: {error_msg}")
        return False, False  # 失败


def process_files_range(
    file_list: List,
    start_index: int,
    end_index: int,
    thread_id: int,
    output_path: str,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
) -> Dict:
    """
    处理指定范围的文件

    Args:
        file_list: 所有文件的列表
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        thread_id: 线程ID
        output_path: 输出目录路径
        delete_source_file: 是否删除原始文件
        save_dir: 保存目录（如果提供，则在删除前先保存文件到此目录）

    Returns:
        dict: 处理结果
    """
    # 转换路径字符串为 Path 对象（支持多进程序列化）
    file_list_paths = [Path(f) if isinstance(f, str) else f for f in file_list]
    output_path_obj = Path(output_path) if isinstance(output_path, str) else output_path

    success_count = 0
    error_count = 0

    for i in range(start_index, end_index + 1):
        if i >= len(file_list_paths):
            break

        file = file_list_paths[i]
        try:
            success, skipped = process_single_file(
                file,
                output_path_obj,
                delete_source_file,
                save_dir,
            )
            if skipped:
                error_count += 1
            elif success:
                success_count += 1
            else:
                error_count += 1
        except Exception as e:
            error_count += 1
            error_msg = str(e) if isinstance(e, (ValueError, OSError)) else repr(e)
            file_name = file.name if hasattr(file, "name") else str(file)
            logger.error(f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}")

    result = {
        "thread_id": thread_id,
        "start_index": start_index,
        "end_index": end_index,
        "total_processed": success_count + error_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }

    return result


def run(config: Dict):
    """运行数据解析任务

    从配置信息中读取解析配置，执行数据解析操作。

    Args:
        config: 配置信息字典，包含以下字段：
            - log: 日志配置字典
            - scraper: 抓取器配置字典（包含浏览器配置）
            - parser: 解析配置字典
                - enabled: 是否启用解析任务
                - parser_dir: 解析文件读取目录
                - save_dir: 解析结果保存目录
                - output_dir: 输出目录（JSON 文件保存目录）
                - max_workers: 并发数（可选，默认根据 CPU 数计算）
            - store: 存储配置字典（包含 SQLite 配置）
            - 其他可能的配置项
    """
    # 根据配置初始化 logger
    cde_dir = Path(__file__).parent.parent
    default_log_dir = cde_dir / "logs"
    setup_logger_from_config(
        config=config,
        logger_name=__name__,
        default_log_filename="parser.log",
        default_log_dir=default_log_dir,
    )

    # 从配置中读取解析目录和输出目录（配置已在程序启动时验证）
    parser_config = config.get("parser", {})
    parser_dir = parser_config.get("parser_dir", "spiders/cde/files")
    output_dir = parser_config.get("output_dir", "")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")

    # 初始化路径（包括 save_dir 的处理）
    parser_path, output_path, save_dir = initialize_paths(
        parser_dir, output_dir, save_dir
    )
    if parser_path is None or output_path is None:
        return

    # 获取 HTML 文件列表
    file_list = get_html_files(parser_path)
    if file_list is None:
        return

    # 记录文件信息
    logger.info(f"解析目录: {parser_path}")
    logger.info(f"找到 {len(file_list)} 个 HTML 文件")
    logger.info(f"输出目录: {output_path}")

    total_files = len(file_list)
    if total_files == 0:
        logger.info("没有文件需要处理")
        return

    # 合理默认并发度：根据 CPU 数和任务类型计算
    max_workers = parser_config.get("max_workers")
    if max_workers is None:
        cpu_count_val = cpu_count()
        # HTML 解析是 CPU 密集型，默认使用 CPU 核心数
        max_workers = cpu_count_val
        logger.info(
            f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"
        )
    else:
        max_workers = int(max_workers)

    # 确保 max_workers 至少为 1
    if max_workers < 1:
        max_workers = 1

    # 多进程处理（HTML 解析是 CPU 密集型任务，使用进程池）
    logger.info(f"并发数量: {max_workers}")
    logger.info(f"平均每个任务处理: {total_files // max_workers} 个文件")
    logger.info(f"多余文件分配: {total_files % max_workers} 个")

    # 使用任务分配函数（索引从0开始）
    tasks = calculate_thread_tasks(total_files, max_workers, start_index=0)

    # 构建任务参数（将 Path 转换为字符串以支持多进程序列化）
    file_list_str = [str(f) for f in file_list]
    output_path_str = str(output_path)
    save_dir_str = str(save_dir) if save_dir else None
    task_args = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            output_path_str,
            delete_source_file,
            save_dir_str,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 使用进程池（HTML 解析是 CPU 密集型任务）
    results = run_process_pool_tasks(
        task_args,
        process_files_range,
        max_workers=max_workers,
        desc="解析 HTML 文件",
    )

    # 汇总统计信息
    total_success = sum(r.get("success_count", 0) for r in results)
    total_error = sum(r.get("error_count", 0) for r in results)

    # 记录统计信息
    logger.info(f"处理完成: 成功 {total_success} 个，失败 {total_error} 个")
