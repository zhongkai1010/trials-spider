"""CHICTR 数据抓取日志格式化模块

提供统一的日志格式化函数，用于生成标准化的日志消息。
优化点 #10 - 日志格式统一：所有日志消息使用统一的格式化函数。
"""


def format_data_insert_success(thread_id: int, registration_number: str) -> str:
    """格式化数据插入成功日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 新增数据成功：注册号={registration_number}"


def format_data_exists(thread_id: int, registration_number: str) -> str:
    """格式化数据已存在日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 数据已存在，跳过：注册号={registration_number}"


def format_data_insert_error(
    thread_id: int, registration_number: str, error: Exception
) -> str:
    """格式化数据插入失败日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 新增数据失败：注册号={registration_number}, 错误={error}"


def format_page_range_start(thread_id: int, start_page: int, end_page: int) -> str:
    """格式化页面范围处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页
        end_page: 结束页

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 开始处理页面范围：第 {start_page} 页到第 {end_page} 页"


def format_page_start(
    thread_id: int, start_page: int, end_page: int, page_num: int
) -> str:
    """格式化单页处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 开始处理第 {page_num} 页"


def format_page_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    page_num: int,
    success_count: int,
    error_count: int,
) -> str:
    """格式化单页处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        success_count: 成功数量
        error_count: 失败数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 完成第 {page_num} 页：成功={success_count}, 失败={error_count}"


def format_page_error(
    thread_id: int, start_page: int, end_page: int, page_num: int, error: Exception
) -> str:
    """格式化单页处理错误日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    error_type = type(error).__name__
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理第 {page_num} 页时出错: "
        f"{error_type} - {error}"
    )


def format_page_range_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    processed_count: int,
    total_success: int,
    total_error: int,
) -> str:
    """格式化页面范围处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 处理页数
        total_success: 总成功数
        total_error: 总失败数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理完成："
        f"总页数={processed_count}, 成功={total_success}, 失败={total_error}"
    )


def format_listening_start(thread_id: int, page_num: int, timeout_seconds: int) -> str:
    """格式化开始监听表格元素日志

    Args:
        thread_id: 线程ID
        page_num: 页码
        timeout_seconds: 超时时间（秒，优化点 #1）

    Returns:
        str: 格式化后的日志消息
    """
    # 优化点 #1 - 硬编码超时时间配置化：使用传入的超时时间参数
    timeout_minutes = timeout_seconds / 60
    return f"线程 {thread_id} 开始监听表格元素（页面 {page_num}），超时时间：{timeout_minutes:.1f}分钟"


def format_page_invalid(thread_id: int, page_num: int) -> str:
    """格式化页面或上下文无效日志

    Args:
        thread_id: 线程ID
        page_num: 页码

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 页面或上下文无效，退出监听循环（页面 {page_num}）"


def format_table_found(thread_id: int, page_num: int, rows_count: int) -> str:
    """格式化找到表格元素日志

    Args:
        thread_id: 线程ID
        page_num: 页码
        rows_count: 行数

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 在页面 {page_num} 找到表格元素，共 {rows_count} 行"


def format_page_operation_error(thread_id: int, page_num: int, error: Exception) -> str:
    """格式化页面操作异常日志

    Args:
        thread_id: 线程ID
        page_num: 页码
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 页面操作异常（{error}），退出监听循环（页面 {page_num}）"


def format_context_access_error(thread_id: int, page_num: int, error: Exception) -> str:
    """格式化访问 context.pages 异常日志

    Args:
        thread_id: 线程ID
        page_num: 页码
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 访问 context.pages 异常（{error}），退出监听循环（页面 {page_num}）"


def format_context_exception(thread_id: int, page_num: int, elapsed_time: float) -> str:
    """格式化 context 异常日志

    Args:
        thread_id: 线程ID
        page_num: 页码
        elapsed_time: 耗时（秒）

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} context 异常，退出监听循环（页面 {page_num}，耗时 {elapsed_time:.1f}秒）"


def format_listening_timeout(thread_id: int, page_num: int, elapsed_time: float) -> str:
    """格式化监听表格元素超时日志

    Args:
        thread_id: 线程ID
        page_num: 页码
        elapsed_time: 耗时（秒）

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} 监听表格元素超时（{elapsed_time:.1f}秒），"
        f"页面 {page_num} 未找到表格元素"
    )


def format_batch_insert_success(thread_id: int, insert_count: int) -> str:
    """格式化批量插入成功日志

    Args:
        thread_id: 线程ID
        insert_count: 插入数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 批量插入 {insert_count} 条数据成功"


def format_batch_update_success(thread_id: int, update_count: int) -> str:
    """格式化批量更新成功日志

    Args:
        thread_id: 线程ID
        update_count: 更新数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 批量更新 {update_count} 条数据成功"


def format_batch_operation_fallback(thread_id: int, error: Exception) -> str:
    """格式化批量操作失败回退日志

    Args:
        thread_id: 线程ID
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 批量操作失败，回退到逐条处理: {error}"


def format_tab_switch(thread_id: int) -> str:
    """格式化标签页切换日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 当前页面无表格，切换到最后一个标签页继续监听"


def format_database_close_error(thread_id: int, error: Exception) -> str:
    """格式化数据库关闭错误日志

    Args:
        thread_id: 线程ID
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 关闭数据库连接时出错: {error}"


def format_stop_request(thread_id: int) -> str:
    """格式化停止请求日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 收到停止请求，退出页面处理循环"


def format_browser_connection_error_exit(
    thread_id: int, start_page: int, end_page: int, processed_count: int
) -> str:
    """格式化浏览器连接错误退出日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 已处理页数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 检测到浏览器连接错误，"
        f"已处理 {processed_count} 页，正在退出..."
    )


def format_browser_resources_cleared(thread_id: int) -> str:
    """格式化浏览器资源引用已清空日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 已清空浏览器资源引用，准备返回结果..."


def format_result_built(thread_id: int) -> str:
    """格式化结果已构建日志

    Args:
        thread_id: 线程ID

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 结果已构建，正在退出函数..."


def format_cleanup_browser_resources_error(thread_id: int, error: Exception) -> str:
    """格式化清理浏览器资源异常日志

    Args:
        thread_id: 线程ID
        error: 异常对象

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} 清理浏览器资源时发生异常（已忽略）："
        f"{type(error).__name__} - {str(error)}"
    )
