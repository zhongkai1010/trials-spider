"""腾讯地图地理编码相关工具.

封装地理编码 API 调用与返回结果中省市区字段的解析, 供 geocoder worker 等模块复用.
"""

from __future__ import annotations

from typing import Any

import requests

from common.log import Logger

TENCENT_MAP_API_URL = "https://apis.map.qq.com/ws/geocoder/v1/"


def call_geocoder_api(address: str, logger: Logger, timeout: int = 10, *, api_key: str = "") -> dict[str, Any] | None:
    """调用腾讯地图地理编码 API.

    Args:
        address: 地址字符串.
        logger: 日志对象.
        timeout: 请求超时时间(秒), 默认 10 秒.
        api_key: 腾讯地图 WebService API Key.

    Returns:
        API 返回的 result 字典; 请求失败或业务错误时返回 None.
    """
    if not address or not address.strip():
        return None

    if not api_key:
        logger.warning("腾讯地图 API Key 未配置，跳过地理编码请求")
        return None

    try:
        params = {
            "key": api_key,
            "address": address.strip(),
        }
        response = requests.get(TENCENT_MAP_API_URL, params=params, timeout=timeout)
        response.raise_for_status()

        data = response.json()

        # status 非 0 表示接口层错误
        if data.get("status") != 0:
            error_message = data.get("message", "未知错误")
            logger.warning(
                "API 返回错误: status={}, message={}",
                data.get("status"),
                error_message,
            )
            return None

        result = data.get("result")
        if not result:
            logger.warning("API 返回结果为空: address={}", address)
            return None

        return result

    except requests.exceptions.Timeout:
        logger.warning("API 请求超时: address={}, timeout={}", address, timeout)
        return None
    except requests.exceptions.RequestException as e:
        logger.exception(
            "API 请求失败: address={}, error={}",
            address,
            e,
        )
        return None
    except Exception as e:
        logger.exception(
            "解析 API 响应失败: address={}, error={}",
            address,
            e,
        )
        return None


def extract_address_components(
    result: dict[str, Any],
) -> tuple[str | None, str | None, str | None]:
    """从地理编码 API 的 result 中提取省市区.

    Args:
        result: API 返回的 result 字典.

    Returns:
        (province, city, district), 缺失时为 None.
    """
    address_components = result.get("address_components")
    if not address_components:
        return None, None, None

    province = address_components.get("province")
    city = address_components.get("city")
    district = address_components.get("district")

    province = province.strip() if province else None
    city = city.strip() if city else None
    district = district.strip() if district else None

    # 直辖市等场景下 province 可能为空, 用 city 兜底
    if not province or province == "":
        if city:
            province = city

    return province, city, district
