"""download worker 日志格式化。"""


def format_task_range(task_num: int, start: int, end: int, count: int) -> str:
    return f"  任务 {task_num}: 索引 {start + 1} 到 {end} (共 {count} 条)"


def format_download_start(total_count: int, max_workers: int) -> str:
    return f"开始下载任务，共 {total_count} 条数据，使用 {max_workers} 个线程..."


def format_thread_start(thread_id: int, start_index: int, end_index: int) -> str:
    return f"  线程 {thread_id} 开始处理索引范围：{start_index + 1} 到 {end_index}"


def format_trial_complete(thread_id: int, registration_number: str, success: bool) -> str:
    status = "完成" if success else "失败"
    return f"  线程 {thread_id} 处理{status}：注册号={registration_number}"


def format_batch_update_success(thread_id: int, updated_count: int) -> str:
    return f"  线程 {thread_id} 批量更新 {updated_count} 条记录的 is_download 字段"


def format_batch_update_fallback(thread_id: int, error: Exception) -> str:
    return f"  线程 {thread_id} 批量更新失败，回退到逐条更新: {error}"


def format_database_close_error(thread_id: int, error: Exception) -> str:
    return f"  线程 {thread_id} 关闭数据库连接时出错: {error}"


def format_download_error(thread_id: int, registration_number: str, error: Exception) -> str:
    return f"  线程 {thread_id} 下载失败：注册号={registration_number}, 错误={error}"


def format_update_is_download_error(thread_id: int, registration_number: str, error: Exception) -> str:
    return f"  线程 {thread_id} 更新 is_download 失败：注册号={registration_number}, 错误={error}"
