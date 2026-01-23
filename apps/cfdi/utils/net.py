"""网络请求工具模块

封装 requests.post 请求逻辑，从配置文件中读取相关配置（超时、请求头、重试等），
响应内容解析为 JSON 格式。
"""

import configparser
import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests

from common.sqlite import SQLiteClient


def _get_api_headers(config: configparser.ConfigParser) -> Dict[str, str]:
    """从配置中构建 API POST 请求头

    Args:
        config: ConfigParser 对象，已读取配置文件

    Returns:
        Dict[str, str]: 请求头字典
    """
    # POST 请求的请求头
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
    }

    # 从 [api] 节读取 User-Agent
    if config.has_section("api"):
        user_agent = config.get("api", "user_agent", fallback="").strip()
        if user_agent:
            headers["User-Agent"] = user_agent

        # 从 [api] 节读取 Referer
        referer = config.get("api", "referer", fallback="").strip()
        if referer:
            headers["Referer"] = referer

    return headers


def _get_api_timeout(config: configparser.ConfigParser) -> float:
    """从配置中获取 API 请求超时时间

    Args:
        config: ConfigParser 对象，已读取配置文件

    Returns:
        float: 超时时间（秒）
    """
    if config.has_section("api"):
        timeout = config.getfloat("api", "timeout", fallback=30.0)
        return timeout
    return 30.0


def _get_request_delay(config: configparser.ConfigParser) -> float:
    """从配置中获取请求间隔时间

    Args:
        config: ConfigParser 对象，已读取配置文件

    Returns:
        float: 请求间隔时间（秒）
    """
    if config.has_section("api"):
        delay = config.getfloat("api", "request_delay", fallback=1.0)
        return delay
    return 1.0


def _get_retry_count(config: configparser.ConfigParser) -> int:
    """从配置中获取重试次数

    Args:
        config: ConfigParser 对象，已读取配置文件

    Returns:
        int: 重试次数
    """
    if config.has_section("api"):
        retry_count = config.getint("api", "retry_count", fallback=3)
        return retry_count
    return 3


def _get_base_url(config: configparser.ConfigParser) -> str:
    """从配置中获取基础请求地址

    Args:
        config: ConfigParser 对象，已读取配置文件

    Returns:
        str: 基础请求地址

    Raises:
        ValueError: 当配置中不存在 base_url 时抛出
    """
    if config.has_section("api"):
        base_url = config.get("api", "base_url", fallback="").strip()
        if base_url:
            return base_url

    raise ValueError("配置文件中 [api] 节的 base_url 不能为空")


def _parse_response(
    response: requests.Response, url: str, logger: logging.Logger
) -> Dict[str, Any]:
    """解析响应内容为 JSON 格式

    Args:
        response: requests.Response 对象
        url: 请求的 URL（用于日志）
        logger: 日志记录器，由调用者传入

    Returns:
        Dict[str, Any]: JSON 数据（字典）

    Raises:
        ValueError: 当无法解析响应内容为 JSON 时抛出
    """
    # 获取 Content-Type
    content_type = response.headers.get("Content-Type", "")

    logger.debug(
        f"请求成功: status_code={response.status_code}, "
        f"content_type={content_type}, url={url}"
    )

    # 直接解析为 JSON
    try:
        json_data = response.json()
        logger.debug(f"解析为 JSON 数据: url={url}")
        return json_data
    except ValueError as e:
        error_msg = f"响应解析为 JSON 失败: url={url}, error={e}"
        logger.error(error_msg)
        raise ValueError(error_msg) from e


def post_request(
    config: configparser.ConfigParser,
    logger: logging.Logger,
    data: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """发送 POST 请求，响应内容解析为 JSON 格式

    Args:
        config: ConfigParser 对象，已读取配置文件
        logger: 日志记录器，必须传入
        data: POST 请求体数据（字典格式，会自动转换为 application/x-www-form-urlencoded），默认为 None
        params: URL 查询参数字典，默认为 None

    Returns:
        Dict[str, Any]: JSON 数据（字典）

    Raises:
        requests.RequestException: 当所有重试都失败时抛出最后一次请求的异常
        ValueError: 当配置中 base_url 为空时抛出，或当无法解析响应内容为 JSON 时抛出
    """
    # 从配置中获取基础 URL
    url = _get_base_url(config)

    # 从配置中获取重试次数
    retry_count = _get_retry_count(config)

    # 获取配置
    headers = _get_api_headers(config)
    timeout = _get_api_timeout(config)
    request_delay = _get_request_delay(config)

    # 构建参数字典（URL 查询参数）
    request_params = params.copy() if params else {}

    # 构建请求体数据（POST 数据）
    request_data = data.copy() if data else {}

    # 请求前的日志
    logger.info(
        f"准备发送 POST 请求: url={url}, params={request_params}, "
        f"data={request_data}, retry_count={retry_count}"
    )

    last_exception: Optional[Exception] = None

    # 重试循环
    for attempt in range(retry_count + 1):
        try:
            # 如果不是第一次请求，等待请求间隔时间
            if attempt > 0:
                logger.debug(
                    f"等待 {request_delay} 秒后重试（第 {attempt + 1}/{retry_count + 1} 次）"
                )
                time.sleep(request_delay)

            logger.debug(
                f"发送 POST 请求: url={url}, params={request_params}, "
                f"data={request_data}, attempt={attempt + 1}/{retry_count + 1}"
            )

            # 发送 POST 请求
            # data 参数会自动转换为 application/x-www-form-urlencoded 格式
            response = requests.post(
                url,
                params=request_params,
                data=request_data,
                headers=headers,
                timeout=timeout,
            )

            # 检查 HTTP 状态码
            response.raise_for_status()

            # 解析响应
            result = _parse_response(response, url, logger)

            # 请求成功的日志
            content_type = response.headers.get("Content-Type", "unknown")
            logger.info(
                f"POST 请求成功: url={url}, status_code={response.status_code}, "
                f"content_type={content_type}, result_type=JSON, "
                f"attempt={attempt + 1}/{retry_count + 1}"
            )

            return result

        except requests.Timeout as e:
            last_exception = e
            logger.warning(
                f"请求超时（{timeout}秒）: url={url}, "
                f"attempt={attempt + 1}/{retry_count + 1}, error={e}"
            )

        except requests.HTTPError as e:
            last_exception = e
            status_code = e.response.status_code if e.response else "unknown"
            logger.warning(
                f"HTTP 错误: url={url}, status_code={status_code}, "
                f"attempt={attempt + 1}/{retry_count + 1}, error={e}"
            )

        except requests.RequestException as e:
            last_exception = e
            logger.warning(
                f"请求异常: url={url}, attempt={attempt + 1}/{retry_count + 1}, error={e}"
            )

        except Exception as e:
            last_exception = e
            logger.error(
                f"未知错误: url={url}, attempt={attempt + 1}/{retry_count + 1}, error={e}",
                exc_info=True,
            )

    # 所有重试都失败
    error_msg = (
        f"请求失败，已重试 {retry_count + 1} 次: url={url}, error={last_exception}"
    )
    logger.error(error_msg)
    if last_exception:
        raise last_exception
    raise requests.RequestException(error_msg)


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
        from datetime import datetime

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
                from utils.page import has_html_tags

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
