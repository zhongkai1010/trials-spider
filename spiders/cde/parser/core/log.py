"""CDE 数据解析日志记录模块

提供结构化的日志记录函数，统一日志格式。
"""

import logging

logger = logging.getLogger(__name__)


def log_file_sorting(sort_by: str, sort_order: str, file_count: int) -> None:
    """
    记录文件排序信息

    Args:
        sort_by: 排序方式
        sort_order: 排序顺序
        file_count: 文件数量
    """
    logger.info(f"文件列表已按 {sort_by} ({sort_order}) 排序，共 {file_count} 个文件")


def log_rerun_mode(matched_count: int, total_count: int) -> None:
    """
    记录失败清单重跑模式信息

    Args:
        matched_count: 匹配的文件数量
        total_count: 总文件数量
    """
    logger.info(
        "启用失败清单重跑模式: 命中 %s/%s 个文件",
        matched_count,
        total_count,
    )


def log_parser_dir(parser_dir) -> None:
    """
    记录解析目录信息

    Args:
        parser_dir: 解析目录路径
    """
    logger.info(f"解析目录: {parser_dir}")


def log_file_count(file_count: int) -> None:
    """
    记录文件数量信息

    Args:
        file_count: 文件数量
    """
    logger.info(f"找到 {file_count} 个 HTML 文件")


def log_database_path(database_path: str) -> None:
    """
    记录数据库路径信息

    Args:
        database_path: 数据库路径
    """
    logger.info(f"数据库路径: {database_path}")


def log_auto_workers(cpu_count_val: int, max_workers: int) -> None:
    """
    记录自动设置并发数信息

    Args:
        cpu_count_val: CPU 核心数
        max_workers: 设置的并发数
    """
    logger.info(
        f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"
    )


def log_workers_count(max_workers: int) -> None:
    """
    记录并发数量信息

    Args:
        max_workers: 并发数量
    """
    logger.info(f"并发数量: {max_workers}")


def log_batch_mode(batch_size: int, batch_count: int, batch_delay: float) -> None:
    """
    记录批处理模式信息

    Args:
        batch_size: 批次大小
        batch_count: 总批次数
        batch_delay: 批处理延迟（秒）
    """
    logger.info(
        f"启用批处理模式: 批次大小={batch_size}, "
        f"总批次数={batch_count}, "
        f"批处理延迟={batch_delay}秒"
    )


def log_batch_start(batch_index: int, batch_count: int, file_count: int) -> None:
    """
    记录批次开始处理信息

    Args:
        batch_index: 当前批次索引（从1开始）
        batch_count: 总批次数
        file_count: 本批次文件数量
    """
    logger.info(f"开始处理批次 {batch_index}/{batch_count}，文件数量: {file_count}")


def log_batch_complete(
    batch_index: int,
    batch_count: int,
    batch_success: int,
    batch_error: int,
    batch_duration: float,
) -> None:
    """
    记录批次完成信息

    Args:
        batch_index: 当前批次索引（从1开始）
        batch_count: 总批次数
        batch_success: 成功数量
        batch_error: 失败数量
        batch_duration: 耗时（秒）
    """
    logger.info(
        f"批次 {batch_index}/{batch_count} 完成: "
        f"成功={batch_success}, 失败={batch_error}, "
        f"耗时={batch_duration:.2f}秒"
    )


def log_estimated_remaining(estimated_seconds: float) -> None:
    """
    记录预计剩余时间信息

    Args:
        estimated_seconds: 预计剩余时间（秒）
    """
    logger.info(
        f"预计剩余时间: {estimated_seconds:.1f}秒 ({estimated_seconds / 60:.1f}分钟)"
    )


def log_batch_error(batch_index: int, batch_count: int, error: Exception) -> None:
    """
    记录批次处理异常信息

    Args:
        batch_index: 当前批次索引（从1开始）
        batch_count: 总批次数
        error: 异常对象
    """
    logger.error(
        f"批次 {batch_index}/{batch_count} 处理异常: {error}",
        exc_info=True,
    )


def log_gc_after_batch(batch_index: int) -> None:
    """
    记录批次后垃圾回收信息

    Args:
        batch_index: 当前批次索引（从1开始）
    """
    logger.debug(f"批次 {batch_index} 后执行垃圾回收")


def log_thread_skip_file(thread_id: int, file_name: str, reason: str) -> None:
    """
    记录线程跳过文件信息

    Args:
        thread_id: 线程ID
        file_name: 文件名
        reason: 跳过原因
    """
    logger.warning(f"线程 {thread_id} 跳过文件 {file_name}: {reason}")


def log_thread_success(thread_id: int, file_name: str) -> None:
    """
    记录线程成功处理文件信息

    Args:
        thread_id: 线程ID
        file_name: 文件名
    """
    logger.info(f"线程 {thread_id} 成功处理文件 {file_name}")


def log_thread_failure(thread_id: int, file_name: str, reason: str) -> None:
    """
    记录线程处理文件失败信息

    Args:
        thread_id: 线程ID
        file_name: 文件名
        reason: 失败原因
    """
    logger.error(f"线程 {thread_id} 处理文件 {file_name} 失败: {reason}")


def log_thread_error(thread_id: int, file_name: str, error_msg: str) -> None:
    """
    记录线程处理文件异常信息

    Args:
        thread_id: 线程ID
        file_name: 文件名
        error_msg: 错误消息
    """
    logger.error(f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}")


def log_get_html_files_error(error_msg: str) -> None:
    """
    记录获取 HTML 文件列表失败信息

    Args:
        error_msg: 错误消息
    """
    logger.error(f"获取 HTML 文件列表失败: {error_msg}")


def log_unknown_sort_method(sort_by: str) -> None:
    """
    记录未知排序方式警告

    Args:
        sort_by: 排序方式
    """
    logger.warning(f"未知的排序方式: {sort_by}，将不进行排序")


def log_sort_error(error_msg: str) -> None:
    """
    记录文件排序失败警告

    Args:
        error_msg: 错误消息
    """
    logger.warning(f"文件排序失败: {error_msg}，返回原始列表")


def log_fail_list_not_found(path: str) -> None:
    """
    记录失败清单文件不存在错误

    Args:
        path: 文件路径
    """
    logger.error(f"失败清单文件不存在: {path}")


def log_fail_list_read_error(path: str, error_msg: str) -> None:
    """
    记录读取失败清单文件失败错误

    Args:
        path: 文件路径
        error_msg: 错误消息
    """
    logger.error(f"读取失败清单文件失败: {path}，错误: {error_msg}")


def log_save_file_error(save_dir: str, error_msg: str) -> None:
    """
    记录保存文件错误

    Args:
        save_dir: 保存目录
        error_msg: 错误消息
    """
    logger.error(f"保存文件到 {save_dir} 时出错: {error_msg}")


def log_process_file_error(file_name: str, error_msg: str) -> None:
    """
    记录处理文件错误

    Args:
        file_name: 文件名
        error_msg: 错误消息
    """
    logger.error(f"处理文件 {file_name} 时出错: {error_msg}")
