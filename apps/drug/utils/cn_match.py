"""药品中文匹配 API 与结果回写辅助函数."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from openai import OpenAI

from database.repositories.drug.trials_drug_name import TrialsDrugNameRepository


def create_cn_match_api_client(*, api_key: str, api_url: str) -> OpenAI:
    """创建药品中文匹配 API 客户端.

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


def call_drug_cn_match_api(
    client: OpenAI,
    *,
    clean_name: str,
    api_model: str,
) -> dict[str, Any]:
    """调用第三方 API，将药品别名匹配为正式通用名.

    Args:
        client: OpenAI 兼容客户端
        clean_name: 待匹配的 clean_name
        api_model: 模型名称

    Returns:
        API 返回的 JSON 字典；解析失败时返回空字典
    """
    instructions = (
        "你是药品名称规范化助手。用户输入可能是别名/简称/商品名/英文名等，请尽量通过联网检索或权威信息匹配正式药品通用名。"
        "你必须返回 JSON，且只返回 JSON。"
        '{"full_name":"...", "drug_type":"...", "dosage_form":"...", "specification":"..."}'
        "其中 drug_type/dosage_form/specification 若无法确定请返回空字符串。"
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
    standard_list: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """由 raw_clean_name 构建去重索引（同键保留首条），供线程只读查找.

    Args:
        standard_list: ``fetch_all_for_cn_match`` 返回的标准药品列表

    Returns:
        raw_clean_name -> 标准药品字段字典
    """
    standard_index: dict[str, dict[str, Any]] = {}
    for item in standard_list:
        raw = str(item.get("raw_clean_name") or "").strip()
        if not raw or raw in standard_index:
            continue
        standard_index[raw] = dict(item)
    return standard_index


def _is_manual_from_standard_row(standard_row: Mapping[str, Any]) -> int:
    """从标准药品记录解析 is_manual（与 trials_drug.is_manual 一致）."""
    return 1 if int(standard_row.get("is_manual") or 0) else 0


def apply_drug_cn_match_result(
    repo: TrialsDrugNameRepository,
    *,
    record_id: int,
    clean_name: str,
    api_data: Mapping[str, Any],
    standard_index: Mapping[str, dict[str, Any]],
) -> bool:
    """将 API 匹配结果回写到 trials_drug_name.

    优先按 API 返回的 full_name 在标准药品索引中查找；命中则回写 clean_name 与药品属性字段。
    ``is_manual`` 取自命中的 ``trials_drug`` 记录，不再固定写 1。

    Args:
        repo: 药品名称仓储
        record_id: 待更新记录 id
        clean_name: 当前 clean_name
        api_data: API 返回 JSON
        standard_index: 标准药品 raw_clean_name 索引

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
            drug_type=str(local_hit.get("drug_type") or "").strip() or None,
            dosage_form=str(local_hit.get("dosage_form") or "").strip() or None,
            specification=str(local_hit.get("specification") or "").strip() or None,
            is_manual=_is_manual_from_standard_row(local_hit),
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
        drug_type=str(standard_row.get("drug_type") or api_data.get("drug_type") or "").strip() or None,
        dosage_form=str(standard_row.get("dosage_form") or api_data.get("dosage_form") or "").strip() or None,
        specification=str(standard_row.get("specification") or api_data.get("specification") or "").strip() or None,
        is_manual=_is_manual_from_standard_row(standard_row),
    )
