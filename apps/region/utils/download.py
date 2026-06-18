"""Region 下载工具：下载图片等资源并转为 base64.

提供根据 URL 下载图片并转换为 base64 字符串的出口函数，供 parser_country_code 等调用。
"""

import base64
from typing import Optional

import requests
import urllib3

from common.log import Logger


def download_image_to_base64(
    url: str,
    logger: Logger,
    *,
    timeout: float = 15.0,
    verify: bool = True,
) -> Optional[str]:
    """根据图片 URL 下载内容并转为 base64 字符串。

    Args:
        url: 图片完整 URL。
        logger: 日志记录器。
        timeout: 请求超时秒数，默认 15.0。
        verify: 是否校验 HTTPS 证书，默认 True；目标站证书过期时可传 False。

    Returns:
        成功时返回 base64 字符串（不含 data:image/...;base64, 前缀），失败时返回 None。
    """
    if not (url or "").strip():
        return None
    if not verify:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    try:
        resp = requests.get(url, timeout=timeout, verify=verify)
        resp.raise_for_status()
        raw = resp.content
        if not raw:
            logger.debug("  图片内容为空: {}", url)
            return None
        return base64.b64encode(raw).decode("ascii")
    except requests.RequestException as e:
        logger.warning("  下载图片失败 {}: {}", url, e)
        return None
    except Exception as e:
        logger.warning("  图片转 base64 异常 {}: {}", url, e)
        return None
