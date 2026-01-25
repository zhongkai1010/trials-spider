"""CTR 日志格式化。"""


def format_page_range_start(thread_id: int, start_page: int, end_page: int) -> str:
    return f"线程 {thread_id} 开始处理页面范围：第 {start_page} 页到第 {end_page} 页"


def format_page_start(thread_id: int, start_page: int, end_page: int, page_num: int) -> str:
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 开始处理第 {page_num} 页"


def format_page_complete(
    thread_id: int, start_page: int, end_page: int, page_num: int, success_count: int, error_count: int
) -> str:
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 完成第 {page_num} 页：成功={success_count}, 失败={error_count}"


def format_page_error(thread_id: int, start_page: int, end_page: int, page_num: int, error: Exception) -> str:
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理第 {page_num} 页时出错: {type(error).__name__} - {error}"


def format_page_range_complete(
    thread_id: int, start_page: int, end_page: int, processed_count: int, total_success: int, total_error: int
) -> str:
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理完成：总页数={processed_count}, 成功={total_success}, 失败={total_error}"


def format_browser_connection_error_exit(
    thread_id: int, start_page: int, end_page: int, processed_count: int
) -> str:
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 检测到浏览器连接错误，已处理 {processed_count} 页，正在退出..."


def format_browser_resources_cleared(thread_id: int) -> str:
    return f"线程 {thread_id} 已清空浏览器资源引用，准备返回结果..."


def format_result_built(thread_id: int) -> str:
    return f"线程 {thread_id} 结果已构建，正在退出函数..."


def format_cleanup_browser_resources_error(thread_id: int, error: Exception) -> str:
    return f"线程 {thread_id} 清理浏览器资源时发生异常（已忽略）：{type(error).__name__} - {str(error)}"


# parser 用
def format_file_process_success(thread_id: int, file_name: str) -> str:
    return f"线程 {thread_id} 处理文件 {file_name} 成功"


def format_file_process_failed(thread_id: int, file_name: str) -> str:
    return f"线程 {thread_id} 处理文件 {file_name} 失败"


def format_file_process_skipped(thread_id: int, file_name: str) -> str:
    return f"线程 {thread_id} 处理文件 {file_name} 失败: 跳过（没有注册号）"


def format_file_process_error(thread_id: int, file_name: str, error_msg: str) -> str:
    return f"线程 {thread_id} 处理文件 {file_name} 时出错: {error_msg}"


def format_file_save_error(save_path: str, error_msg: str) -> str:
    return f"保存文件到 {save_path} 时出错: {error_msg}"


def format_file_process_error_simple(file_name: str, error_msg: str) -> str:
    return f"处理文件 {file_name} 时出错: {error_msg}"


def format_max_workers_auto_set(cpu_count_val: int, max_workers: int) -> str:
    return f"未指定并发数，根据 CPU 核心数 ({cpu_count_val}) 自动设置为: {max_workers}"


def format_avg_files_per_task(total_files: int, max_workers: int) -> str:
    return f"平均每个任务处理: {total_files // max_workers} 个文件"


def format_extra_files(total_files: int, max_workers: int) -> str:
    return f"多余文件分配: {total_files % max_workers} 个"


def format_task_complete(total_success: int, total_error: int) -> str:
    return f"处理完成: 成功 {total_success} 个，失败 {total_error} 个"


def format_data_insert_success(registration_number: str) -> str:
    return f"新增数据成功：注册号={registration_number}"


def format_data_update_success(registration_number: str) -> str:
    return f"更新数据成功：注册号={registration_number}"
