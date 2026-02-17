"""采集区划信息 task 模块.

职责:
1. 统一入口 task: 根据参数执行「仅将 children 转表行并写入」或「按 level 从库取父级、批量异步请求子级并写入」.
2. 批量异步请求: 每批并发请求, 每批请求完成后一次性写入数据库.
3. 每次 HTTP 请求的原始 JSON 响应在本模块内按约定命名落盘.
4. 写库操作在本模块内完成 (insert_region_dmfw_mca_many / get_rows_by_level).
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.region_dmfw_mca import get_rows_by_level, insert_region_dmfw_mca_many

PathTuple = Tuple[str, str, str, str]
ROOT_PATH: PathTuple = ("", "", "", "")

# 单次请求超时 (秒)
_REQUEST_TIMEOUT = 30.0


def _node_to_row(node: Dict[str, Any], parent_path: PathTuple) -> Optional[Dict[str, Any]]:
    """将接口节点转为表行. parent_path 为父级 (province, city, district, street)."""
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
    if level == 0 or level == 1:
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
    """将 data.children 转为表行列表 (level 从节点取). level=0 也会写入."""
    rows = []
    for node in children:
        r = _node_to_row(node, parent_path)
        if r is not None:
            rows.append(r)
    return rows


def _write_json(
    download_dir: Optional[Path],
    filename: str,
    data: Any,
    logger: logging.Logger,
) -> None:
    """通用 JSON 写入辅助函数."""
    if download_dir is None:
        return
    try:
        download_dir.mkdir(parents=True, exist_ok=True)
        filepath = download_dir / filename
        filepath.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        logger.warning("  写入 JSON 文件失败: %s (%s)", filename, e)


def save_root_response(
    *,
    download_dir: Path,
    data: Any,
    logger: logging.Logger,
) -> None:
    """保存一级全国数据到固定文件 0_0_全国_空_空.json."""
    _write_json(download_dir, "0_0_全国_空_空.json", data, logger)


async def _fetch_one(
    session: aiohttp.ClientSession,
    url: str,
    code: str,
    path: PathTuple,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """异步请求一个 code 的子级.

    返回:
    - children_rows: 解析后的表行列表, 用于写入数据库;
    - children_raw: 接口返回的 data.children 原始数组, 用于整批写入 JSON 文件.
    """
    params = {"maxLevel": 1, "code": code}
    try:
        timeout = aiohttp.ClientTimeout(total=_REQUEST_TIMEOUT)
        async with session.get(url, params=params, timeout=timeout) as resp:
            resp.raise_for_status()
            data = await resp.json()
    except Exception:
        return [], []

    children_rows: List[Dict[str, Any]] = []
    children_raw: List[Dict[str, Any]] = []

    if not isinstance(data, dict):
        return children_rows, children_raw

    node_data = data.get("data")
    if not isinstance(node_data, dict):
        return children_rows, children_raw

    child_list = node_data.get("children") or []
    if isinstance(child_list, list):
        children_raw = list(child_list)

    for node in child_list:
        r = _node_to_row(node, path)
        if r is not None:
            children_rows.append(r)

    return children_rows, children_raw


async def _fetch_batch_and_write(
    session: aiohttp.ClientSession,
    url: str,
    batch: List[Dict[str, Any]],
    db: SQLiteClient,
    pbar: Any,
    logger: logging.Logger,
    parent_level: int,
    download_dir: Optional[Path],
) -> int:
    """并发请求一批父级, 汇总为表行后一次性写入数据库, 返回本批插入条数."""
    tasks = []
    meta: List[Tuple[str, PathTuple]] = []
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

    rows: List[Dict[str, Any]] = []
    for i, r in enumerate(results):
        code, path = meta[i]
        if isinstance(r, BaseException):
            logger.warning("  code=%s 请求失败: %s", code, r)
            continue

        if not (isinstance(r, tuple) and len(r) == 2):
            continue

        children_rows, children_raw = r

        # 一条请求一个文件: code_level_province_city_district.json
        province, city, district, _ = path
        p = (province or "").strip() or "无"
        c = (city or "").strip() or "无"
        d = (district or "").strip() or "无"
        filename = f"{code}_{parent_level}_{p}_{c}_{d}.json"
        _write_json(download_dir, filename, children_raw, logger)

        if isinstance(children_rows, list):
            rows.extend(children_rows)

    if not rows:
        return 0
    return insert_region_dmfw_mca_many(db, rows)


def _fetch_level_children_async(
    parents: List[Dict[str, Any]],
    get_list_url: str,
    db: SQLiteClient,
    logger: logging.Logger,
    progress_desc: str,
    batch_count: int = 10,
    parent_level: int = 1,
    download_dir: Optional[Path] = None,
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
                        session,
                        get_list_url,
                        batch,
                        db,
                        pbar,
                        logger,
                        parent_level,
                        download_dir,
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
    download_dir: Optional[Path] = None,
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
        return insert_region_dmfw_mca_many(db, rows) if rows else 0

    if level is not None and get_list_url and logger is not None and progress_desc is not None:
        parents = get_rows_by_level(db, level)
        return _fetch_level_children_async(
            parents,
            get_list_url,
            db,
            logger,
            progress_desc,
            batch_count,
            level,
            download_dir,
        )

    return 0
