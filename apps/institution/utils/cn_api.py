"""中文机构 API 调用工具。"""

from __future__ import annotations

import json

from openai import OpenAI


def create_cn_api_client(*, api_key: str, api_url: str) -> OpenAI:
    """创建中文机构 API 客户端。"""
    key = (api_key or "").strip()
    url = (api_url or "").strip()
    if not key:
        raise ValueError("cn_api.api_key 未配置")
    if not url:
        raise ValueError("cn_api.api_url 未配置")
    return OpenAI(api_key=key, base_url=url)


def _extract_json_from_chat_completion(resp: object) -> dict:
    """从 chat.completions 响应中提取 JSON 对象。"""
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


def call_cn_api(client: OpenAI, *, clean_name: str) -> dict:
    """调用中文机构 API，返回 JSON 字典。"""
    instructions = (
        "你是机构名称规范化助手。用户输入可能是别名/简称/旧称，请尽量通过联网检索或权威信息匹配正式名称。"
        "你必须返回 JSON，且只返回 JSON。"
        '{"full_name":"...", "province":"...", "city":"...", "district":"...", "address":"..."}'
        "其中 province/city/district/address 若无法确定请返回空字符串。"
    )
    resp = client.chat.completions.create(
        model="qwen3.5-plus",
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": (clean_name or "").strip()},
        ],
        response_format={"type": "json_object"},
        extra_body={"enable_search": True},
    )
    return _extract_json_from_chat_completion(resp)
