"""民政部地名服务库（dmfw）区划采集辅助函数。

职责（纯业务/IO，不含线程池与步骤编排）：
1. 将 getList 返回的节点转换为 region_dmfw_mca 表行。
2. 按 level 从库取父级，批量异步请求子级并写入数据库。
3. 每次 HTTP 请求的原始 JSON 响应按约定命名落盘。

并发编排（``with self.step``、计数汇总）由 ``DmfwMcaWorker`` 负责。
"""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import aiohttp

from common.tqdm import create_tqdm

PathTuple = tuple[str, str, str, str]
ROOT_PATH: PathTuple = ("", "", "", "")

_REQUEST_TIMEOUT = 30.0


def node_to_row(node: dict[str, Any], parent_path: PathTuple) -> dict[str, Any] | None:
    """将单个区划节点转换为 region_dmfw_mca 表行。

    Args:
        node: getList 返回的单个节点（含 name/code/type/level）。
        parent_path: 父级路径四元组 (province, city, district, street)。

    Returns:
        表行字典；node 为空时仍返回以空串填充的行。
    """
    p, c, d, _s = parent_path
    name = str((node or {}).get("name") or "")
    code = str((node or {}).get("code") or "")
    type_val = str((node or {}).get("type") or "")
    level = _parse_level((node or {}).get("level"))
    if level in (0, 1):
        path: PathTuple = (name, "", "", "")
    elif level == 2:
        path = (p, name, "", "")
    elif level == 3:
        path = (p, c, name, "")
    elif level == 4:
        path = (p, c, d, name)
    else:
        path = parent_path
    province, city, district, street = path
    return {
        "code": code,
        "level": str(level),
        "type": type_val,
        "province": province,
        "city": city,
        "district": district,
        "street": street,
    }


def _parse_level(raw_level: Any) -> int:
    """解析节点 level 字段为整数，无法识别时回退为 1。

    Args:
        raw_level: 节点中的原始 level 值（可能为 int/float/str/None）。

    Returns:
        归一化后的层级整数。
    """
    if raw_level is None:
        return 1
    if isinstance(raw_level, (int, float)):
        return int(raw_level)
    return int(raw_level) if str(raw_level).isdigit() else 1


def children_to_rows(children: list[dict[str, Any]], parent_path: PathTuple) -> list[dict[str, Any]]:
    """将 children 节点列表批量转换为表行列表。

    Args:
        children: 子节点列表。
        parent_path: 父级路径四元组。

    Returns:
        表行字典列表（已剔除 None）。
    """
    rows = []
    for node in children:
        row = node_to_row(node, parent_path)
        if row is not None:
            rows.append(row)
    return rows


def _write_json(
    download_dir: Path | None,
    filename: str,
    data: Any,
    logger: logging.Logger,
) -> None:
    """将响应数据写入指定目录的 JSON 文件（失败仅告警不抛出）。

    Args:
        download_dir: 落盘目录；为 None 时不写入。
        filename: 目标文件名。
        data: 待序列化的数据。
        logger: 日志记录器。
    """
    if download_dir is None:
        return
    try:
        download_dir.mkdir(parents=True, exist_ok=True)
        filepath = download_dir / filename
        filepath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("  写入 JSON 文件失败: {} ({})", filename, exc)


def save_root_response(*, download_dir: Path, data: Any, logger: logging.Logger) -> None:
    """保存一级（全国）响应的原始 JSON。

    Args:
        download_dir: 当日落盘目录。
        data: 一级响应的 data 节点。
        logger: 日志记录器。
    """
    _write_json(download_dir, "0_0_全国_空_空.json", data, logger)


async def _fetch_one(
    session: aiohttp.ClientSession,
    url: str,
    code: str,
    path: PathTuple,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """异步请求单个父级的子节点。

    Args:
        session: aiohttp 会话。
        url: getList 接口地址。
        code: 父级区划编码。
        path: 父级路径四元组。

    Returns:
        (子节点表行列表, 子节点原始列表)；请求失败时返回 (空, 空)。
    """
    params = {"maxLevel": 1, "code": code}
    try:
        timeout = aiohttp.ClientTimeout(total=_REQUEST_TIMEOUT)
        async with session.get(url, params=params, timeout=timeout) as resp:
            resp.raise_for_status()
            data = await resp.json()
    except Exception:
        return [], []

    if not isinstance(data, dict):
        return [], []
    node_data = data.get("data")
    if not isinstance(node_data, dict):
        return [], []

    child_list = node_data.get("children") or []
    children_raw = list(child_list) if isinstance(child_list, list) else []
    children_rows = children_to_rows(children_raw, path)
    return children_rows, children_raw


async def _fetch_batch_and_write(
    session: aiohttp.ClientSession,
    url: str,
    batch: list[dict[str, Any]],
    repo,
    pbar: Any,
    logger: logging.Logger,
    parent_level: int,
    download_dir: Path | None,
) -> int:
    """并发请求一批父级并将其子节点一次性写库。

    Args:
        session: aiohttp 会话。
        url: getList 接口地址。
        batch: 本批父级行列表。
        repo: RegionDmfwMcaRepository 实例。
        pbar: tqdm 进度条。
        logger: 日志记录器。
        parent_level: 父级层级（用于命名落盘文件）。
        download_dir: 落盘目录。

    Returns:
        本批写入条数。
    """
    tasks = []
    meta: list[tuple[str, PathTuple]] = []
    for row in batch:
        code = str(row.get("code") or "")
        if not code:
            continue
        path: PathTuple = (
            str(row.get("province") or ""),
            str(row.get("city") or ""),
            str(row.get("district") or ""),
            str(row.get("street") or ""),
        )
        tasks.append(_fetch_one(session, url, code, path))
        meta.append((code, path))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    pbar.update(len(batch))

    rows: list[dict[str, Any]] = []
    for i, result in enumerate(results):
        code, path = meta[i]
        if isinstance(result, BaseException):
            logger.warning("  code={} 请求失败: {}", code, result)
            continue
        if not (isinstance(result, tuple) and len(result) == 2):
            continue
        children_rows, children_raw = result
        province, city, district, _ = path
        p = (province or "").strip() or "无"
        c = (city or "").strip() or "无"
        d = (district or "").strip() or "无"
        _write_json(download_dir, f"{code}_{parent_level}_{p}_{c}_{d}.json", children_raw, logger)
        if isinstance(children_rows, list):
            rows.extend(children_rows)

    if not rows:
        return 0
    n_ins, _ = repo.upsert_many(rows)
    return n_ins


def fetch_level_children(
    parents: list[dict[str, Any]],
    get_list_url: str,
    repo,
    logger: logging.Logger,
    progress_desc: str,
    batch_count: int = 10,
    parent_level: int = 1,
    download_dir: Path | None = None,
) -> int:
    """按层级批量异步请求子节点并写库（同步入口，内部跑 asyncio）。

    Args:
        parents: 父级行列表。
        get_list_url: getList 接口地址。
        repo: RegionDmfwMcaRepository 实例。
        logger: 日志记录器。
        progress_desc: 进度条描述。
        batch_count: 每批并发请求数。
        parent_level: 父级层级。
        download_dir: 落盘目录。

    Returns:
        本层级总写入条数。
    """
    total = len(parents)
    if total == 0:
        return 0
    batch_size = max(1, batch_count)
    inserted_total = 0

    async def _run() -> None:
        nonlocal inserted_total
        pbar = create_tqdm(total=total, desc=progress_desc, unit="个")
        try:
            async with aiohttp.ClientSession() as session:
                for start in range(0, total, batch_size):
                    batch = parents[start : start + batch_size]
                    inserted_total += await _fetch_batch_and_write(
                        session,
                        get_list_url,
                        batch,
                        repo,
                        pbar,
                        logger,
                        parent_level,
                        download_dir,
                    )
        finally:
            pbar.close()

    asyncio.run(_run())
    return inserted_total
