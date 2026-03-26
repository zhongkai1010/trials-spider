"""用 OpenAI SDK 调用千问 qwen-plus：输入简称返回全称。

运行方式（PowerShell 示例）：
  $env:OPENAI_API_KEY="你的key"
  # 可选：如果你使用 DashScope 的 OpenAI 兼容网关，设置 base_url
  # $env:OPENAI_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
  python -m tests.institution.qwen_plus_fullname_demo
"""

# ruff: noqa: I001

from __future__ import annotations

import json
import re

from openai import OpenAI

API_KEY = "sk-892a313767a24747b3b7aa9dd9e4d4a3"
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


_PAREN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\([^)]*\)"),
    re.compile(r"（[^）]*）"),
    re.compile(r"\[[^\]]*\]"),
    re.compile(r"【[^】]*】"),
)


def _strip_parenthetical(text: str) -> str:
    s = (text or "").strip()
    if not s:
        return ""
    for pat in _PAREN_PATTERNS:
        s = pat.sub("", s)
    return s.strip()


def _truncate_by_suffix_rules(text: str) -> str:
    """按业务规则截断：有“医院”则保留到“医院”；否则有“中心”则保留到“中心”。"""
    s = (text or "").strip()
    if not s:
        return ""
    i_hospital = s.find("医院")
    if i_hospital >= 0:
        return s[: i_hospital + len("医院")].strip()
    i_center = s.find("中心")
    if i_center >= 0:
        return s[: i_center + len("中心")].strip()
    return s


def _extract_text_from_chat_completion(resp: object) -> str:
    try:
        choices = getattr(resp, "choices", None)
        if not isinstance(choices, list) or not choices:
            return ""
        msg = getattr(choices[0], "message", None)
        content = getattr(msg, "content", None) if msg is not None else None
        return str(content or "").strip()
    except Exception:
        return ""


def _extract_json_from_chat_completion(resp: object) -> dict:
    text = _extract_text_from_chat_completion(resp)
    if not text:
        return {}
    try:
        v = json.loads(text)
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def main() -> None:
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

    short_name = "安医二附院"
    short_name = _truncate_by_suffix_rules(_strip_parenthetical(short_name))

    instructions = (
        "你是机构名称规范化助手。用户输入可能是别名/简称/旧称，请尽量通过联网检索或权威信息匹配正式名称。"
        "你必须返回 JSON，且只返回 JSON（不要 markdown，不要多余文字）。"
        "JSON 结构如下："
        '{"full_name":"...", "province":"...", "city":"...", "district":"...", "address":"..."}'
        "其中 province/city/district/address 若无法确定请返回空字符串。"
        "不要输出括号以及括号内内容，尽量不要符号，不要擅自补全或改写语义。"
        "若名称包含“医院”，full_name 必须截断到“医院”（含“医院”）；"
        "若不含“医院”但包含“中心”，full_name 必须截断到“中心”（含“中心”）。"
    )

    resp = client.chat.completions.create(
        model="qwen-plus",
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": short_name},
        ],
        response_format={"type": "json_object"},
        extra_body={"enable_search": True},
    )

    # 打印原始响应，便于排查（choices、usage 等）
    try:
        print(resp.model_dump_json(indent=2, ensure_ascii=False))
    except Exception:
        try:
            print(resp)
        except Exception:
            pass

    data = _extract_json_from_chat_completion(resp)
    full_name = str(data.get("full_name") or "").strip()
    full_name = _truncate_by_suffix_rules(_strip_parenthetical(full_name))
    data["full_name"] = full_name
    data["address"] = str(data.get("address") or "").strip()
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
