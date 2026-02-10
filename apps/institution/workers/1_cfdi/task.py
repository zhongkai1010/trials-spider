"""CFDI数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import json
import logging
from typing import Callable, Dict

from apps.institution.utils.config import CIDFConfig
from common.database import DatabaseConfig, SQLiteClient
from database.cfdi_institutions import fetch_cfdi_institutions_range
from database.trials_benchmark_institutions import (
    alias_cn_exists_in_any_row,
    get_aliases_cn_json_by_name_cn,
    upsert_trials_benchmark_institution_cn,
)
from utils.name import normalize_and_pick_primary_cn, remove_trial_institution_terms


def merge_aliases_cn_json(existing_json: str | None, new_alias: str) -> str:
    """合并 aliases_cn（JSON 数组字符串），去重且保持顺序。

    - existing_json 为空则初始化为 [new_alias]
    - existing_json 非法/非数组时，兜底当作单个字符串别名
    """
    alias = (new_alias or "").strip()
    if not alias:
        return json.dumps([], ensure_ascii=False)

    aliases: list[str] = []
    if existing_json:
        try:
            data = json.loads(existing_json)
            if isinstance(data, list):
                aliases.extend([str(x).strip() for x in data if str(x).strip()])
            else:
                s = str(data).strip()
                if s:
                    aliases.append(s)
        except Exception:
            s = str(existing_json).strip()
            if s:
                aliases.append(s)

    aliases.append(alias)

    seen: set[str] = set()
    deduped: list[str] = []
    for a in aliases:
        aa = (a or "").strip()
        if not aa or aa in seen:
            continue
        seen.add(aa)
        deduped.append(aa)

    return json.dumps(deduped, ensure_ascii=False)


def _pick_first_entity_raw(s: str) -> str:
    """从原始字符串提取“第一个机构实体”（括号内忽略分隔空白）。

    逻辑与 normalize_and_pick_primary_cn 的“取第一个实体”一致，但这里保留原始字符，不做 normalize。
    """
    text = (s or "").strip()
    if not text:
        return ""

    depth = 0
    first = []
    for ch in text:
        if ch in ("(", "（"):
            depth += 1
            first.append(ch)
            continue
        if ch in (")", "）"):
            if depth > 0:
                depth -= 1
            first.append(ch)
            continue
        if depth == 0 and ch.isspace():
            break
        first.append(ch)

    return "".join(first).strip()


def _extract_suffix_parentheses_content_raw(s: str) -> str | None:
    """提取原始字符串末尾括号对中的内容（支持中英文括号与嵌套）。"""
    text = (s or "").strip()
    if not text:
        return None

    if not text.endswith((")", "）")):
        return None

    bal = 0
    open_idx = -1
    for i in range(len(text) - 1, -1, -1):
        ch = text[i]
        if ch in (")", "）"):
            bal += 1
        elif ch in ("(", "（"):
            if bal > 0:
                bal -= 1
                if bal == 0:
                    open_idx = i
                    break
    if open_idx < 0:
        return None

    content = text[open_idx + 1 : -1].strip()
    return content or None


def extract_aliases_cn_from_institution_name_raw(institution_name_raw: str) -> list[str]:
    """从 institution_name_raw 提取别名列表（用于写入 aliases_cn）。

    规则：
    - 仅处理“第一个机构实体”的末尾括号内容：A(别名1、别名2) -> ["别名1","别名2"]
    - 分隔符支持：顿号/中英文逗号/分号/斜杠/竖线/空白
    - 若未提取到括号别名，则回退为 [institution_name_raw]（至少保留一个原始名称）
    """
    first_entity = _pick_first_entity_raw(institution_name_raw)
    if not first_entity:
        return []

    content = _extract_suffix_parentheses_content_raw(first_entity)
    if not content:
        return [institution_name_raw.strip()]

    # 统一分隔符为逗号，再 split
    seps = ("、", "，", ",", "；", ";", "|", "/", "\\", "\t", "\n", "\r")
    normalized = content
    for sep in seps:
        normalized = normalized.replace(sep, ",")
    # 空格也作为分隔符（括号内容里经常用空格并列多个医院名）
    normalized = normalized.replace("  ", " ")
    normalized = normalized.replace(" ", ",")

    parts = [p.strip() for p in normalized.split(",") if p.strip()]
    # 去重保持顺序
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        if p in seen:
            continue
        seen.add(p)
        out.append(p)
    return out or [institution_name_raw.strip()]


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CIDFConfig,
    logger: logging.Logger,
    *,
    progress_cb: Callable[[int], None] | None = None,
) -> Dict[str, int]:
    """处理指定区间的CFDI记录，提取机构名称并写入 trials_benchmark_institutions。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: CFDI配置对象
        logger: 日志对象
        progress_cb: 全局进度条更新回调（线程内只调用更新，不创建进度条）

    Returns:
        包含 inserted, skipped, error 的字典
    """

    stats = {"inserted": 0, "skipped": 0, "error": 0}
    total = end_idx - start_idx + 1

    read_db: SQLiteClient | None = None
    write_db: SQLiteClient | None = None
    try:
        db_cfg = DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False)
        read_db = SQLiteClient(config.cfdi_db_path, db_cfg)
        write_db = SQLiteClient(config.database_path, db_cfg)
        rows = fetch_cfdi_institutions_range(read_db, start_idx, total)

        for row in rows:
            institution_name_raw = row.get("institution_name") or ""
            if not institution_name_raw.strip():
                stats["skipped"] += 1
                if progress_cb is not None:
                    progress_cb(1)
                continue

            registration_number = row.get("registration_number") or ""
            try:
                # 先从原始名称提取 aliases；若任一别名已存在于任意 aliases_cn，则跳过（避免重复累计）
                aliases_to_add = extract_aliases_cn_from_institution_name_raw(institution_name_raw)
                if any(alias_cn_exists_in_any_row(write_db, alias_cn=a) for a in aliases_to_add):
                    stats["skipped"] += 1
                    if progress_cb is not None:
                        progress_cb(1)
                    continue

                # name_cn: 先 normalize_and_pick_primary_cn，再移除“临床试验机构”等噪声词
                name_cn = normalize_and_pick_primary_cn(institution_name_raw)
                name_cn = remove_trial_institution_terms(name_cn)
                if not name_cn:
                    stats["skipped"] += 1
                    if progress_cb is not None:
                        progress_cb(1)
                    continue

                existing_aliases_cn = get_aliases_cn_json_by_name_cn(write_db, name_cn=name_cn)
                aliases_cn = existing_aliases_cn
                for a in aliases_to_add:
                    aliases_cn = merge_aliases_cn_json(aliases_cn, a)
                ok = upsert_trials_benchmark_institution_cn(
                    db=write_db,
                    name_cn=name_cn,
                    aliases_cn=aliases_cn,
                    country="中国",
                    province=row.get("province"),
                    city=row.get("city"),
                    district=row.get("district"),
                    address=row.get("address"),
                )
                if ok:
                    stats["inserted"] += 1
                else:
                    stats["skipped"] += 1
            except Exception as e:
                stats["error"] += 1
                logger.error(
                    "CFDI 写入失败: registration_number=%s, name=%s, error=%s",
                    registration_number,
                    institution_name_raw,
                    e,
                    exc_info=True,
                )
            if progress_cb is not None:
                progress_cb(1)
    except Exception as e:
        logger.error(
            "CFDI 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        if read_db is not None:
            read_db.close()
        if write_db is not None:
            write_db.close()
    return stats
