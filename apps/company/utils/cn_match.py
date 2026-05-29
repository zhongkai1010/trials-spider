"""申办方中文匹配 API 与结果回写辅助函数."""

from __future__ import annotations

import json
from typing import Any, Dict, Mapping

from openai import OpenAI

from databse.repositories.trials_company_name import TrialsCompanyNameRepository


def create_cn_match_api_client(*, api_key: str, api_url: str) -> OpenAI:
    """创建申办方中文匹配 API 客户端.

    Args:
        api_key: 第三方 API 密钥
        api_url: 第三方 API 基础地址

    Returns:
        OpenAI 兼容客户端实例
    """
    key = (api_key or "").strip()
    url = (api_url or "").strip()
    if not key:
        raise ValueError("cn_match.api_key 未配置")
    if not url:
        raise ValueError("cn_match.api_url 未配置")
    return OpenAI(api_key=key, base_url=url)


def _extract_json_from_chat_completion(resp: object) -> dict[str, Any]:
    """从 chat.completions 响应中提取 JSON 对象."""
    try:
        choices = getattr(resp, "choices", None)
        if not isinstance(choices, list) or not choices:
            return {}
        msg = getattr(choices[0], "message", None)
        content = getattr(msg, "content", None) if msg is not None else None
        raw = str(content or "").strip()
        if not raw:
            return {}
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def call_company_cn_match_api(
    client: OpenAI,
    *,
    clean_name: str,
    api_model: str,
) -> dict[str, Any]:
    """调用第三方 API，将申办方别名匹配为正式企业名称.

    Args:
        client: OpenAI 兼容客户端
        clean_name: 待匹配的 clean_name
        api_model: 模型名称

    Returns:
        API 返回的 JSON 字典；解析失败时返回空字典
    """
    instructions = (
        "你是企业名称规范化助手。用户输入可能是别名/简称/旧称，请尽量通过联网检索或权威信息匹配正式企业全称。"
        "你必须返回 JSON，且只返回 JSON。"
        '{"full_name":"...", "province":"...", "city":"...", "district":"...", "address":"..."}'
        "其中 province/city/district/address 若无法确定请返回空字符串。"
    )
    resp = client.chat.completions.create(
        model=(api_model or "qwen3.5-plus").strip(),
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": (clean_name or "").strip()},
        ],
        response_format={"type": "json_object"},
        extra_body={"enable_search": True},
    )
    return _extract_json_from_chat_completion(resp)


def build_standard_index_for_cn_match(
    standard_list: list[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    """由 raw_clean_name 构建去重索引（同键保留首条），供线程只读查找.

    Args:
        standard_list: ``fetch_all_for_cn_match`` 返回的标准企业列表

    Returns:
        raw_clean_name -> 标准企业字段字典
    """
    standard_index: Dict[str, Dict[str, Any]] = {}
    for item in standard_list:
        raw = str(item.get("raw_clean_name") or "").strip()
        if not raw or raw in standard_index:
            continue
        standard_index[raw] = dict(item)
    return standard_index


def apply_company_cn_match_result(
    repo: TrialsCompanyNameRepository,
    *,
    record_id: int,
    clean_name: str,
    api_data: Mapping[str, Any],
    standard_index: Mapping[str, Dict[str, Any]],
) -> bool:
    """将 API 匹配结果回写到 trials_company_name.

    优先按 API 返回的 full_name 在标准企业索引中查找；命中则回写 clean_name 与地址字段。

    Args:
        repo: 企业名称仓储
        record_id: 待更新记录 id
        clean_name: 当前 clean_name
        api_data: API 返回 JSON
        standard_index: 标准企业 raw_clean_name 索引

    Returns:
        匹配并成功回写返回 True，否则 False
    """
    if not clean_name:
        return False

    local_hit = standard_index.get(clean_name)
    if local_hit:
        return repo.update_match_result(
            record_id,
            new_clean_name=str(local_hit.get("clean_name") or clean_name).strip(),
            country=str(local_hit.get("country") or "").strip() or None,
            province=str(local_hit.get("province") or "").strip() or None,
            city=str(local_hit.get("city") or "").strip() or None,
            district=str(local_hit.get("district") or "").strip() or None,
            address=str(local_hit.get("address") or "").strip() or None,
            is_manual=1,
        )

    if not isinstance(api_data, dict):
        return False

    full_name = str(api_data.get("full_name") or "").strip()
    if not full_name:
        return False

    standard_row = standard_index.get(full_name)
    if not standard_row:
        return False

    return repo.update_match_result(
        record_id,
        new_clean_name=str(standard_row.get("clean_name") or full_name).strip(),
        country=str(standard_row.get("country") or api_data.get("country") or "").strip() or None,
        province=str(standard_row.get("province") or api_data.get("province") or "").strip() or None,
        city=str(standard_row.get("city") or api_data.get("city") or "").strip() or None,
        district=str(standard_row.get("district") or api_data.get("district") or "").strip() or None,
        address=str(standard_row.get("address") or api_data.get("address") or "").strip() or None,
        is_manual=1,
    )
