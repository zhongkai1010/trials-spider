"""采集区划信息 task 模块.

职责:
1. 统一入口 task: 根据参数执行「仅将 children 转表行并写入」或「按 level 从库取父级、批量异步请求子级并写入」.
2. 批量异步请求: 每批并发请求, 每批请求完成后一次性写入数据库.
3. 写库操作在本模块内完成 (insert_regions_dmfw_mca_many / get_rows_by_level).
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.regions_dmfw_mca import get_rows_by_level, insert_regions_dmfw_mca_many

PathTuple = Tuple[str, str, str, str]
ROOT_PATH: PathTuple = ("", "", "", "")

# 单次请求超时 (秒)
_REQUEST_TIMEOUT = 30.0


def _node_to_row(node: Dict[str, Any], parent_path: PathTuple) -> Optional[Dict[str, Any]]:
    """将接口节点转为表行. parent_path 为父级 (province, city, district, street).
    level=0 时返回 None, 不写入数据库.
    """
    p, c, d, s = parent_path
    name = str((node or {}).get("name") or "")
    code = str((node or {}).get("code") or "")
    type_val = str((node or {}).get("type") or "")
    raw_level = (node or {}).get("level")
    if raw_level is not None:
        if isinstance(raw_level, (int, float)):
            level = int(raw_level)
        else:
            level = int(raw_level) if str(raw_level).isdigit() else 1
    else:
        level = 1
    if level == 0:
        return None
    if level == 1:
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


def _children_to_rows(children: List[Dict[str, Any]], parent_path: PathTuple) -> List[Dict[str, Any]]:
    """将 data.children 转为表行列表 (level 从节点取). level=0 不写入, 已过滤."""
    rows = []
    for node in children:
        r = _node_to_row(node, parent_path)
        if r is not None:
            rows.append(r)
    return rows


async def _fetch_one(
    session: aiohttp.ClientSession,
    url: str,
    code: str,
    path: PathTuple,
) -> List[Dict[str, Any]]:
    """异步请求一个 code 的子级, 返回该节点解析出的表行列表. 失败返回 []."""
    params = {"maxLevel": 1, "code": code}
    try:
        timeout = aiohttp.ClientTimeout(total=_REQUEST_TIMEOUT)
        async with session.get(url, params=params, timeout=timeout) as resp:
            resp.raise_for_status()
            data = await resp.json()
    except Exception:
        return []
    if not isinstance(data, dict):
        return []
    node_data = data.get("data")
    if not isinstance(node_data, dict):
        return []
    child_list = node_data.get("children") or []
    rows = []
    for node in child_list:
        r = _node_to_row(node, path)
        if r is not None:
            rows.append(r)
    return rows


async def _fetch_batch_and_write(
    session: aiohttp.ClientSession,
    url: str,
    batch: List[Dict[str, Any]],
    db: SQLiteClient,
    pbar: Any,
    logger: logging.Logger,
) -> int:
    """并发请求一批父级, 汇总为表行后一次性写入数据库, 返回本批插入条数."""
    tasks = []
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

    results = await asyncio.gather(*tasks, return_exceptions=True)
    pbar.update(len(batch))

    rows: List[Dict[str, Any]] = []
    for i, r in enumerate(results):
        if isinstance(r, BaseException):
            code = str(batch[i].get("code") or "")
            logger.warning("  code=%s 请求失败: %s", code, r)
            continue
        if isinstance(r, list):
            rows.extend(r)

    if not rows:
        return 0
    return insert_regions_dmfw_mca_many(db, rows)


def _fetch_level_children_async(
    parents: List[Dict[str, Any]],
    get_list_url: str,
    db: SQLiteClient,
    logger: logging.Logger,
    progress_desc: str,
    batch_count: int = 10,
) -> int:
    """按 batch_count 分批异步请求子级, 每批请求完成后一次性写入数据库. 返回总插入条数."""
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
                    n = await _fetch_batch_and_write(
                        session, get_list_url, batch, db, pbar, logger
                    )
                    inserted_total += n
        finally:
            pbar.close()

    asyncio.run(_run())
    return inserted_total


def task(
    *,
    children: Optional[List[Dict[str, Any]]] = None,
    parent_path: Optional[PathTuple] = None,
    level: Optional[int] = None,
    get_list_url: Optional[str] = None,
    db: Optional[SQLiteClient] = None,
    logger: Optional[logging.Logger] = None,
    progress_desc: Optional[str] = None,
    batch_count: int = 10,
) -> int:
    """统一入口: 根据参数执行不同逻辑, 写库在本模块内完成, 返回本步插入条数.

    - 步骤2 (一级数据): 传入 children, parent_path, db. 将 children 转为表行并写入, 返回插入条数.
    - 步骤3~5 (二/三/四级): 传入 level, get_list_url, db, logger, progress_desc, batch_count.
      从库按 level 取父级列表, 批量异步请求子级, 每批请求后写入, 返回插入条数.
    """
    if db is None:
        return 0

    if children is not None and parent_path is not None:
        rows = _children_to_rows(children, parent_path)
        return insert_regions_dmfw_mca_many(db, rows) if rows else 0

    if (
        level is not None
        and get_list_url
        and logger is not None
        and progress_desc is not None
    ):
        parents = get_rows_by_level(db, level)
        return _fetch_level_children_async(
            parents, get_list_url, db, logger, progress_desc, batch_count
        )

    return 0
