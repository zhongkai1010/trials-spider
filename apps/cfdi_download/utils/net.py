"""
网络请求工具模块

提供页面下载和保存功能。
"""

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests

from common.sqlite import SQLiteClient

from utils.html import has_html_tags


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
                if not has_html_tags(content):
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
