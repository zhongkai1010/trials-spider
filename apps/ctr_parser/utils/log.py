"""日志格式化函数模块（apps 版）

提供 CTR 解析相关的日志格式化函数，供 apps/ctr_parser 使用。
日志配置函数已统一放在 common/log.py 中，请从 common.log 导入。
"""


# =============================================================================
# 日志格式化函数
# =============================================================================


def format_file_process_success(thread_id: int, file_name: str) -> str:
    """格式化文件处理成功日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 成功"


def format_file_process_failed(thread_id: int, file_name: str) -> str:
    """格式化文件处理失败日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 失败"


def format_file_process_skipped(thread_id: int, file_name: str) -> str:
    """格式化文件处理跳过日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 失败: 跳过（没有注册号）"


def format_file_process_error(thread_id: int, file_name: str, error_msg: str) -> str:
    """格式化文件处理错误日志"""
    return f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}"


def format_file_save_error(save_path: str, error_msg: str) -> str:
    """格式化文件保存错误日志"""
    return f"保存文件到 {save_path} 时出错: {error_msg}"


def format_file_process_error_simple(file_name: str, error_msg: str) -> str:
    """格式化文件处理错误日志（简单版本）"""
    return f"处理文件 {file_name} 时出错: {error_msg}"


def format_max_workers_auto_set(cpu_count_val: int, max_workers: int) -> str:
    """格式化并发数自动设置日志"""
    return f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"


def format_avg_files_per_task(total_files: int, max_workers: int) -> str:
    """格式化平均每个任务处理文件数日志"""
    return f"平均每个任务处理: {total_files // max_workers} 个文件"


def format_extra_files(total_files: int, max_workers: int) -> str:
    """格式化多余文件分配日志"""
    return f"多余文件分配: {total_files % max_workers} 个"


def format_task_complete(total_success: int, total_error: int) -> str:
    """格式化任务完成日志"""
    return f"处理完成: 成功 {total_success} 个，失败 {total_error} 个"


def format_data_insert_success(registration_number: str) -> str:
    """格式化数据插入成功日志"""
    return f"新增数据成功：注册号={registration_number}"


def format_data_update_success(registration_number: str) -> str:
    """格式化数据更新成功日志"""
    return f"更新数据成功：注册号={registration_number}"


def format_data_write_error(registration_number: str, error_msg: str) -> str:
    """格式化数据写入错误日志"""
    return f"写入数据失败：注册号={registration_number}，错误={error_msg}"
