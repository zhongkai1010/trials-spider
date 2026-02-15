"""CFDI 请求工具模块

提供 CFDI 专用的页面下载等逻辑。HTTP 请求与重试使用 common.http。
"""

import logging
from datetime import datetime
from pathlib import Path

from common.database import SQLiteClient
from common.file import (
    sanitize_filename,
    validate_filename,
    validate_path_safety,
)
from common.http import get_request_text
from utils.page import has_html_tags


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
    """下载并保存单个页面。使用 common.http.get_request_text，含重试。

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
        request_delay: 重试前等待时间（秒）

    Returns:
        bool: 是否成功
    """
    try:
        # 根据备案号前缀判断请求方法
        if registration_number.startswith("药临床机构备字"):
            method = "handle07"
        elif registration_number.startswith("械临机构备"):
            method = "handle04"
        else:
            logger.warning(
                "线程 %d 备案号前缀未知: %s，使用默认 method=handle07",
                thread_id,
                registration_number,
            )
            method = "handle07"

        timestamp_ms = int(datetime.now().timestamp() * 1000)
        params = {
            "method": method,
            "compId": company_id,
            "_": timestamp_ms,
        }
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

        content = get_request_text(
            base_url,
            logger,
            params=params,
            headers=headers,
            timeout=timeout,
            retry_count=retry_count,
            request_delay=request_delay,
        )

        if not has_html_tags(content):
            logger.warning(
                "线程 %d 响应内容不包含 HTML 标签: registration_number=%s, company_id=%s",
                thread_id,
                registration_number,
                company_id,
            )
            return False

        valid, _ = validate_filename(registration_number)
        if not valid:
            safe_filename = sanitize_filename(registration_number)
            logger.warning(
                "线程 %d 注册号包含不安全字符，已清理: %s -> %s",
                thread_id,
                registration_number,
                safe_filename,
            )
            registration_number = safe_filename

        filename = f"{registration_number}.html"
        file_path = download_path / filename
        valid, error = validate_path_safety(file_path, download_path)
        if not valid:
            logger.error("线程 %d 文件路径不安全: %s", thread_id, error)
            return False

        file_path.write_text(content, encoding="utf-8")
        logger.info(
            "线程 %d 下载成功: registration_number=%s, company_id=%s, method=%s, url=%s",
            thread_id,
            registration_number,
            company_id,
            method,
            base_url,
        )
        return True

    except Exception as e:
        logger.error(
            "线程 %d 下载异常: registration_number=%s, company_id=%s, error=%s",
            thread_id,
            registration_number,
            company_id,
            e,
            exc_info=True,
        )
        return False
