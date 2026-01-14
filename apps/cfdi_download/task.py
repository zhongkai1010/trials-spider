"""
CFDI 下载任务管理模块

提供下载任务协调等功能。
"""

import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from common.sqlite import DatabaseConfig, SQLiteClient

from utils.database import (
    batch_update_cfdi_institutions_is_download,
    get_cfdi_institutions_undownloaded_data,
    update_cfdi_institution_is_download,
)
from utils.constants import (
    RESULT_KEY_END_INDEX,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_START_INDEX,
    RESULT_KEY_STATUS,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_STATUS_COMPLETED,
)


def _has_html_tags(content: str) -> bool:
    """检查内容是否包含 HTML 标签

    Args:
        content: 响应内容字符串

    Returns:
        bool: 如果包含 HTML 标签返回 True，否则返回 False
    """
    if not content or not content.strip():
        return False

    # 使用正则表达式检查是否包含 HTML 标签
    # 匹配常见的 HTML 标签，如 <html>, <body>, <div>, <p>, <span>, <table> 等
    html_tag_pattern = re.compile(
        r"<[a-zA-Z][a-zA-Z0-9]*[^>]*>", re.IGNORECASE | re.MULTILINE
    )
    return bool(html_tag_pattern.search(content))


def download_and_save_page(
    registration_number: str,
    company_id: str,
    base_url: str,
    download_path: Path,
    thread_db: SQLiteClient,
    thread_id: int,
    logger: logging.Logger,
    timeout: float = 30.0,
    retry_count: int = 3,
    request_delay: float = 1.0,
) -> bool:
    """下载并保存单个页面

    Args:
        registration_number: 备案号
        company_id: 公司ID
        base_url: 基础URL（不包含 method 和 compId 参数）
        download_path: 下载保存路径
        thread_db: 数据库连接
        thread_id: 线程ID
        logger: 日志对象
        timeout: 请求超时时间（秒）
        retry_count: 重试次数
        request_delay: 请求间隔（秒）

    Returns:
        bool: 是否成功
    """
    try:
        # 根据备案号前缀判断请求方法
        # "药临床机构备字" 开头 -> method=handle07
        # "械临机构备" 开头 -> method=handle04
        if registration_number.startswith("药临床机构备字"):
            method = "handle07"
        elif registration_number.startswith("械临机构备"):
            method = "handle04"
        else:
            # 默认使用 handle07
            logger.warning(
                f"线程 {thread_id} 备案号前缀未知: {registration_number}，使用默认 method=handle07"
            )
            method = "handle07"

        # 构建请求参数（包含时间戳参数 _）
        # 生成毫秒级时间戳
        timestamp_ms = int(datetime.now().timestamp() * 1000)
        params = {
            "method": method,
            "compId": company_id,
            "_": timestamp_ms,
        }

        # 请求头（根据实际 curl 请求调整）
        headers = {
            "accept": "*/*",
            "accept-language": "zh-CN,zh;q=0.9",
            "referer": "https://beian.cfdi.org.cn/CTMDS/apps/pub/drugPublic1.jsp",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
            "x-requested-with": "XMLHttpRequest",
            "sec-ch-ua": '"Google Chrome";v="143", "Chromium";v="143", "Not A(Brand";v="24"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
        }

        # 重试逻辑
        last_exception: Optional[Exception] = None
        for attempt in range(retry_count + 1):
            try:
                if attempt > 0:
                    logger.debug(
                        f"线程 {thread_id} 等待 {request_delay} 秒后重试（第 {attempt + 1}/{retry_count + 1} 次）"
                    )
                    time.sleep(request_delay)

                logger.debug(
                    f"线程 {thread_id} 发送请求: url={base_url}, params={params}, "
                    f"attempt={attempt + 1}/{retry_count + 1}"
                )

                # 发送请求
                response = requests.get(
                    base_url, params=params, headers=headers, timeout=timeout
                )
                response.raise_for_status()

                # 获取响应内容
                content = response.text

                # 检查内容是否包含 HTML 标签
                if not _has_html_tags(content):
                    raise ValueError("响应内容不包含 HTML 标签，可能是错误页面或空响应")

                # 验证文件名和路径安全性
                from common.file import (
                    validate_filename,
                    sanitize_filename,
                    validate_path_safety,
                )

                # 验证注册号作为文件名
                valid, error = validate_filename(registration_number)
                if not valid:
                    # 清理文件名
                    safe_filename = sanitize_filename(registration_number)
                    logger.warning(
                        f"线程 {thread_id} 注册号包含不安全字符，已清理: "
                        f"{registration_number} -> {safe_filename}"
                    )
                    registration_number = safe_filename

                filename = f"{registration_number}.html"
                file_path = download_path / filename

                # 验证最终文件路径安全性
                valid, error = validate_path_safety(file_path, download_path)
                if not valid:
                    raise ValueError(f"文件路径不安全: {error}")

                # 保存到文件
                file_path.write_text(content, encoding="utf-8")

                logger.info(
                    f"线程 {thread_id} 下载成功: registration_number={registration_number}, "
                    f"company_id={company_id}, method={method}, url={base_url}"
                )
                return True

            except requests.Timeout as e:
                last_exception = e
                logger.warning(
                    f"线程 {thread_id} 请求超时（{timeout}秒）: url={base_url}, params={params}, "
                    f"attempt={attempt + 1}/{retry_count + 1}, error={e}"
                )

            except requests.HTTPError as e:
                last_exception = e
                status_code = e.response.status_code if e.response else "unknown"
                logger.warning(
                    f"线程 {thread_id} HTTP 错误: url={base_url}, params={params}, "
                    f"status_code={status_code}, attempt={attempt + 1}/{retry_count + 1}, error={e}"
                )

            except requests.RequestException as e:
                last_exception = e
                logger.warning(
                    f"线程 {thread_id} 请求异常: url={base_url}, params={params}, "
                    f"attempt={attempt + 1}/{retry_count + 1}, error={e}"
                )

            except Exception as e:
                last_exception = e
                logger.error(
                    f"线程 {thread_id} 未知错误: url={base_url}, params={params}, "
                    f"attempt={attempt + 1}/{retry_count + 1}, error={e}",
                    exc_info=True,
                )

        # 所有重试都失败
        logger.error(
            f"线程 {thread_id} 下载失败，已重试 {retry_count + 1} 次: "
            f"registration_number={registration_number}, company_id={company_id}, "
            f"method={method}, url={base_url}, error={last_exception}"
        )
        return False

    except Exception as e:
        logger.error(
            f"线程 {thread_id} 下载异常: registration_number={registration_number}, "
            f"company_id={company_id}, error={e}",
            exc_info=True,
        )
        return False


def process_institutions_range(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,
    logger: logging.Logger,
    institutions_pbar: Optional[Any] = None,
) -> Dict:
    """处理指定范围的机构数据

    每个线程按分页处理数据，下载页面并保存。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        download_config: 下载配置字典
        logger: 日志对象
        institutions_pbar: 进度条对象（可选），用于更新下载进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志
    logger.info(
        f"线程 {thread_id} 开始处理: start_index={start_index}, end_index={end_index}"
    )

    # 步骤2: 转换为绝对路径（目录已在 main.py 中创建）
    download_path_abs = Path(download_path).resolve()

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

    try:
        # 步骤4: 从数据库获取该索引范围内的未下载数据
        limit = end_index - start_index
        offset = start_index
        all_institutions = get_cfdi_institutions_undownloaded_data(
            thread_db, limit=limit, offset=offset
        )
        total_count = len(all_institutions)

        # 步骤5: 如果没有数据，直接返回空结果
        if total_count == 0:
            return {
                RESULT_KEY_THREAD_ID: thread_id,
                RESULT_KEY_START_INDEX: start_index,
                RESULT_KEY_END_INDEX: end_index,
                RESULT_KEY_TOTAL_PROCESSED: 0,
                RESULT_KEY_SUCCESS_COUNT: 0,
                RESULT_KEY_ERROR_COUNT: 0,
                RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
            }

        # 步骤6: 从配置中获取下载配置
        page_size = download_config.get("page_size", 10)  # 分页大小（每批处理的记录数）
        use_batch = download_config.get("db_batch_enabled", True)  # 是否启用批量操作
        timeout = download_config.get("timeout", 30.0)  # 请求超时时间
        retry_count = download_config.get("retry_count", 3)  # 重试次数
        request_delay = download_config.get("request_delay", 1.0)  # 请求间隔

        # 步骤7: 初始化统计变量
        total_processed = 0
        total_success = 0
        total_error = 0

        # 步骤8: 按分页循环处理数据（每批处理 page_size 条记录）
        for page_start in range(0, total_count, page_size):
            # 步骤9: 计算当前批次的结束位置（确保不超过总数据量）
            page_end = min(page_start + page_size, total_count)
            # 步骤10: 获取当前批次的数据切片
            page_institutions = all_institutions[page_start:page_end]

            success_count = 0
            error_count = 0
            success_reg_numbers: List[str] = []

            for registration_number, company_id in page_institutions:
                success = download_and_save_page(
                    registration_number,
                    company_id,
                    base_url,
                    download_path_abs,
                    thread_db,
                    thread_id,
                    logger,
                    timeout=timeout,
                    retry_count=retry_count,
                    request_delay=request_delay,
                )

                logger.info(
                    f"线程 {thread_id} 处理完成: registration_number={registration_number}, "
                    f"company_id={company_id}, success={success}"
                )

                if success:
                    success_count += 1
                    if use_batch:
                        success_reg_numbers.append(registration_number)
                    else:
                        try:
                            update_cfdi_institution_is_download(
                                thread_db, registration_number, 1
                            )
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning(
                                f"线程 {thread_id} 更新 is_download 失败: "
                                f"registration_number={registration_number}, error={e}"
                            )
                else:
                    error_count += 1

                if institutions_pbar:
                    institutions_pbar.update(1)
                    institutions_pbar.set_postfix(
                        成功=total_success + success_count,
                        失败=total_error + error_count,
                    )

            if use_batch and success_reg_numbers:
                try:
                    updated = batch_update_cfdi_institutions_is_download(
                        thread_db, success_reg_numbers, is_download=1
                    )
                    logger.info(
                        f"线程 {thread_id} 批量更新 is_download 成功: updated={updated}"
                    )
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"线程 {thread_id} 批量更新失败，回退到逐条更新: error={e}"
                    )
                    for reg_num in success_reg_numbers:
                        try:
                            update_cfdi_institution_is_download(thread_db, reg_num, 1)
                        except (ValueError, OSError, RuntimeError):
                            pass

            total_success += success_count
            total_error += error_count
            total_processed += success_count + error_count

        # 步骤11: 构建并返回处理结果字典
        return {
            RESULT_KEY_THREAD_ID: thread_id,
            RESULT_KEY_START_INDEX: start_index,
            RESULT_KEY_END_INDEX: end_index,
            RESULT_KEY_TOTAL_PROCESSED: total_processed,
            RESULT_KEY_SUCCESS_COUNT: total_success,
            RESULT_KEY_ERROR_COUNT: total_error,
            RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
        }

    finally:
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(f"线程 {thread_id} 关闭数据库连接时发生异常: error={e}")
