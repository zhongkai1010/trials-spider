"""针对 requests 的封装

提供带重试、间隔的 HTTP 请求，参数（url、headers、timeout、retry_count、request_delay）
均由调用方传入。支持 GET（get_request）、POST（post_request）。
"""

import logging
import time
from typing import Any, Dict, Optional

import requests


def _request(
    method: str,
    url: str,
    logger: logging.Logger,
    *,
    data: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
    retry_count: int = 3,
    request_delay: float = 1.0,
) -> requests.Response:
    """统一的 requests 调用：重试、间隔、日志。返回 Response，由调用方解析 body。"""
    request_headers = headers.copy() if headers else {}
    request_params = params.copy() if params else {}
    request_data = data.copy() if data else {}

    logger.info("  准备发送 %s 请求", method)
    logger.info("  URL: %s", url)
    logger.info("  参数: %s", request_params)
    if request_data:
        logger.info("  数据: %s", request_data)
    logger.info("  重试次数: %d", retry_count)

    last_exception: Optional[Exception] = None

    for attempt in range(retry_count + 1):
        try:
            if attempt > 0:
                logger.debug(
                    "等待 %s 秒后重试（第 %d/%d 次）",
                    request_delay,
                    attempt + 1,
                    retry_count + 1,
                )
                time.sleep(request_delay)

            logger.debug(
                "发送 %s 请求: url=%s, attempt=%d/%d",
                method,
                url,
                attempt + 1,
                retry_count + 1,
            )

            response = requests.request(
                method,
                url,
                params=request_params,
                data=request_data,
                headers=request_headers,
                timeout=timeout,
            )
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "unknown")
            logger.info("  %s 请求成功", method)
            logger.info("  url=%s", url)
            logger.info("  status_code=%s", response.status_code)
            logger.info("  content_type=%s", content_type)
            logger.info("  attempt=%d/%d", attempt + 1, retry_count + 1)

            return response

        except requests.Timeout as e:
            last_exception = e
            logger.warning(
                "请求超时（%s秒）: url=%s, attempt=%d/%d, error=%s",
                timeout,
                url,
                attempt + 1,
                retry_count + 1,
                e,
            )

        except requests.HTTPError as e:
            last_exception = e
            status_code = e.response.status_code if e.response else "unknown"
            logger.warning(
                "HTTP 错误: url=%s, status_code=%s, attempt=%d/%d, error=%s",
                url,
                status_code,
                attempt + 1,
                retry_count + 1,
                e,
            )
            # 429 Too Many Requests：等待较长时间再重试，避免持续触发限流
            if e.response is not None and e.response.status_code == 429:
                wait_seconds = 10
                logger.warning("收到 429 Too Many Requests，等待 %d 秒后重试", wait_seconds)
                time.sleep(wait_seconds)

        except requests.RequestException as e:
            last_exception = e
            logger.warning(
                "请求异常: url=%s, attempt=%d/%d, error=%s",
                url,
                attempt + 1,
                retry_count + 1,
                e,
            )

        except Exception as e:
            last_exception = e
            logger.error(
                "未知错误: url=%s, attempt=%d/%d, error=%s",
                url,
                attempt + 1,
                retry_count + 1,
                e,
                exc_info=True,
            )

    error_msg = "请求失败，已重试 %d 次: url=%s, error=%s" % (
        retry_count + 1,
        url,
        last_exception,
    )
    logger.error(error_msg)
    if last_exception:
        raise last_exception
    raise requests.RequestException(error_msg)


def _parse_response_json(
    response: requests.Response, url: str, logger: logging.Logger
) -> Dict[str, Any]:
    """解析 Response 为 JSON 字典。"""
    content_type = response.headers.get("Content-Type", "")

    logger.debug(
        "请求成功: status_code=%s, content_type=%s, url=%s",
        response.status_code,
        content_type,
        url,
    )

    try:
        json_data = response.json()
        logger.debug("解析为 JSON 数据: url=%s", url)
        return json_data
    except ValueError as e:
        error_msg = "响应解析为 JSON 失败: url=%s, error=%s" % (url, e)
        logger.error(error_msg)
        raise ValueError(error_msg) from e


def post_request(
    url: str,
    logger: logging.Logger,
    data: Optional[Dict[str, Any]] = None,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
    retry_count: int = 3,
    request_delay: float = 1.0,
) -> Dict[str, Any]:
    """POST 请求（当前 requests 封装中唯一实现的请求方法），响应按 JSON 解析返回。

    Args:
        url: 请求 URL
        logger: 日志记录器
        data: POST 请求体（字典，自动转为 application/x-www-form-urlencoded），默认为 None
        params: URL 查询参数字典，默认为 None
        headers: 请求头字典，默认为 None（即 {}）
        timeout: 超时时间（秒），默认 30.0
        retry_count: 重试次数，默认 3
        request_delay: 重试前等待时间（秒），默认 1.0

    Returns:
        Dict[str, Any]: 响应 JSON 字典

    Raises:
        requests.RequestException: 所有重试失败时抛出最后一次请求的异常
        ValueError: 响应无法解析为 JSON 时抛出
    """
    response = _request(
        "POST",
        url,
        logger,
        data=data,
        params=params,
        headers=headers,
        timeout=timeout,
        retry_count=retry_count,
        request_delay=request_delay,
    )
    return _parse_response_json(response, url, logger)


def get_request(
    url: str,
    logger: logging.Logger,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
    retry_count: int = 3,
    request_delay: float = 1.0,
) -> Dict[str, Any]:
    """GET 请求，响应按 JSON 解析返回。

    Args:
        url: 请求 URL
        logger: 日志记录器
        params: URL 查询参数字典，默认为 None
        headers: 请求头字典，默认为 None（即 {}）
        timeout: 超时时间（秒），默认 30.0
        retry_count: 重试次数，默认 3
        request_delay: 重试前等待时间（秒），默认 1.0

    Returns:
        Dict[str, Any]: 响应 JSON 字典

    Raises:
        requests.RequestException: 所有重试失败时抛出最后一次请求的异常
        ValueError: 响应无法解析为 JSON 时抛出
    """
    response = _request(
        "GET",
        url,
        logger,
        params=params,
        headers=headers,
        timeout=timeout,
        retry_count=retry_count,
        request_delay=request_delay,
    )
    return _parse_response_json(response, url, logger)


def get_request_text(
    url: str,
    logger: logging.Logger,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
    retry_count: int = 3,
    request_delay: float = 1.0,
) -> str:
    """GET 请求，返回响应正文文本（response.text）。带重试。

    Args:
        url: 请求 URL
        logger: 日志记录器
        params: URL 查询参数字典，默认为 None
        headers: 请求头字典，默认为 None（即 {}）
        timeout: 超时时间（秒），默认 30.0
        retry_count: 重试次数，默认 3
        request_delay: 重试前等待时间（秒），默认 1.0

    Returns:
        str: 响应正文文本

    Raises:
        requests.RequestException: 所有重试失败时抛出
    """
    response = _request(
        "GET",
        url,
        logger,
        params=params,
        headers=headers,
        timeout=timeout,
        retry_count=retry_count,
        request_delay=request_delay,
    )
    return response.text
