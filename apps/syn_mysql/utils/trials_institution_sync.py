"""trials_institution 专用同步：按 clean_name 匹配目标 aliases 平铺索引。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from apps.syn_mysql.utils.mysql import connect_web_mysql, load_columns as load_mysql_columns
from apps.syn_mysql.utils.sqlite import fetch_rows, load_columns as load_sqlite_columns, open_sqlite
from apps.syn_mysql.utils.table_sync_models import SYNC_CHUNK_SIZE, empty_sync_result
from apps.syn_mysql.utils.table_sync_write import insert_rows_with_fallback, update_rows_with_fallback
from common.json_utils import loads_json_string_list, normalize_string_list
from common.log import Logger
from common.mysql import UID_COLUMN, build_common_columns_ordered
from common.tqdm import create_tqdm

TRIALS_INSTITUTION_TABLE = "trials_institution"
INSTITUTION_UPDATE_COLUMNS: tuple[str, ...] = (
    "country",
    "province",
    "city",
    "district",
    "address",
    "registration_time",
    "registration_status",
    "aliases",
)


@dataclass(frozen=True)
class TargetInstitutionSnapshot:
    """目标表机构行快照，用于 aliases 平铺索引与更新。"""

    uid: str
    aliases: str | None


def execute_trials_institution_sync(
    cfg: Any,
    source_db_path: str | Path,
    logger: Logger,
    chunk_size: int = SYNC_CHUNK_SIZE,
) -> dict[str, int]:
    """按 clean_name 与目标 aliases 平铺索引同步 trials_institution。

    处理流程：
    1. 读取 MySQL 目标表全量数据，将 aliases JSON 平铺为 ``别名 -> 目标行快照`` 索引。
    2. 分页读取 SQLite 源表，用 ``clean_name`` 精确匹配平铺索引。
    3. 未命中则插入整行（aliases 规范化排序）；命中则更新地址/登记字段，并合并源/目标 aliases。
    4. 写入成功后刷新平铺索引，避免同批后续行重复插入。

    Args:
        cfg: Worker 配置，须含 SQLite 与 MySQL 连接字段。
        source_db_path: 源 SQLite 数据库路径。
        logger: Worker 日志对象。
        chunk_size: 每批读取行数。

    Returns:
        含 processed/inserted/updated/skipped/error 的同步统计。
    """
    src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)  # 打开源 SQLite
    mysql_conn = connect_web_mysql(cfg)  # 连接目标 MySQL
    try:
        insert_plan = _build_insert_plan(src_conn, mysql_conn, logger)  # 生成插入公共列计划
        if insert_plan is None:  # 公共列不满足策略时终止当前表同步
            return empty_sync_result(error=1)

        alias_index = _load_target_alias_index(mysql_conn, logger)  # 预加载目标 aliases 平铺索引
        stats = empty_sync_result()
        read_col_list = insert_plan.read_col_list
        total_rows = _count_source_rows(src_conn)  # 统计源表总数用于进度条
        last_id = 0

        with create_tqdm(
            total=total_rows,
            desc=f"{TRIALS_INSTITUTION_TABLE} -> {TRIALS_INSTITUTION_TABLE}",
            unit="条",
            ncols=120,
            leave=False,
            position=0,
        ) as pbar:
            while True:  # 按 id 分页直到源表读完
                rows = fetch_rows(src_conn, TRIALS_INSTITUTION_TABLE, read_col_list, last_id, chunk_size)  # 分页读源表
                if not rows:  # 无更多数据时结束循环
                    break

                batch = [dict(row) for row in rows]  # 转为 dict 便于后续字段读写
                last_id = max(int(row["id"]) for row in batch)  # 记录本批最大 id 供下页起点
                to_insert, to_update, skipped = _split_institution_batch(batch, alias_index)  # 按 clean_name 分流
                inserted, insert_errors = insert_rows_with_fallback(  # 批量插入未命中索引的行
                    mysql_conn,
                    TRIALS_INSTITUTION_TABLE,
                    insert_plan.insert_col_list,
                    insert_plan.common_cols,
                    to_insert,
                    logger,
                    (UID_COLUMN,),
                )
                updated, update_errors = update_rows_with_fallback(  # 批量更新命中索引的行
                    mysql_conn,
                    TRIALS_INSTITUTION_TABLE,
                    (UID_COLUMN,),
                    list(INSTITUTION_UPDATE_COLUMNS),
                    to_update,
                    logger,
                )
                _register_alias_index_entries(alias_index, to_insert)  # 新增行写入后补充索引
                _register_alias_index_entries(alias_index, to_update)  # 更新行 aliases 变化后补充索引

                stats["processed"] += len(batch)  # 累加本批处理量
                stats["inserted"] += inserted
                stats["updated"] += updated
                stats["skipped"] += skipped
                stats["error"] += insert_errors + update_errors
                pbar.update(len(batch))  # 推进进度条

        return stats
    except Exception as exc:  # 未预期异常统一记日志并返回 error=1
        logger.exception("  trials_institution 专用同步失败: {}", exc)
        return empty_sync_result(error=1)
    finally:
        mysql_conn.close()  # 释放 MySQL 连接
        src_conn.close()  # 释放 SQLite 连接


@dataclass(frozen=True)
class InsertColumnPlan:
    """trials_institution 插入字段计划。"""

    common_cols: list[str]
    read_col_list: str
    insert_col_list: str


def _build_insert_plan(src_conn: Any, mysql_conn: Any, logger: Logger) -> InsertColumnPlan | None:
    """构建 trials_institution 插入公共列计划。"""
    target_cols = load_mysql_columns(mysql_conn, TRIALS_INSTITUTION_TABLE)  # 目标表列顺序
    source_cols = load_sqlite_columns(src_conn, TRIALS_INSTITUTION_TABLE)  # 源表列集合
    common_cols = build_common_columns_ordered(target_cols, source_cols)  # 按目标顺序取公共列
    if UID_COLUMN not in common_cols:  # 插入必须携带 uid
        logger.error("  trials_institution 公共列缺少 uid")
        return None
    if not common_cols:
        logger.error("  trials_institution 公共列为空")
        return None

    read_cols = list(common_cols)
    if "id" not in read_cols and "id" in source_cols:  # 分页依赖源表 id
        read_cols.append("id")

    return InsertColumnPlan(
        common_cols=common_cols,
        read_col_list=", ".join(read_cols),
        insert_col_list=", ".join(common_cols),
    )


def _count_source_rows(src_conn: Any) -> int:
    """统计源 trials_institution 行数。"""
    row = src_conn.execute(f"SELECT COUNT(*) FROM `{TRIALS_INSTITUTION_TABLE}`").fetchone()
    return int(row[0]) if row else 0


def _load_target_alias_index(mysql_conn: Any, logger: Logger) -> dict[str, TargetInstitutionSnapshot]:
    """加载 MySQL 目标表并构建 aliases 平铺索引。"""
    alias_index: dict[str, TargetInstitutionSnapshot] = {}
    sql = f"SELECT `{UID_COLUMN}`, `aliases` FROM `{TRIALS_INSTITUTION_TABLE}`"
    with mysql_conn.cursor() as cur:
        cur.execute(sql)  # 读取目标表 uid 与 aliases 用于构建索引
        rows = cur.fetchall()

    for row in rows:  # 逐行将目标 aliases 平铺进索引
        uid = str(row.get(UID_COLUMN) or "").strip()
        if not uid:  # 无 uid 的行无法参与后续按 uid 更新
            continue
        snapshot = TargetInstitutionSnapshot(uid=uid, aliases=row.get("aliases"))
        for alias in loads_json_string_list(snapshot.aliases):  # aliases 中每个字符串平铺为一条索引
            if alias not in alias_index:  # 同别名保留首条，避免覆盖已有映射
                alias_index[alias] = snapshot

    logger.info("  trials_institution 目标 aliases 平铺索引条目数: {}", len(alias_index))
    return alias_index


def _split_institution_batch(
    batch: list[dict[str, Any]],
    alias_index: dict[str, TargetInstitutionSnapshot],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """按源 clean_name 是否命中目标 aliases 平铺索引拆分本批数据。"""
    to_insert: list[dict[str, Any]] = []
    to_update: list[dict[str, Any]] = []
    skipped = 0

    for row in batch:  # 逐行判断新增或更新
        clean_name = str(row.get("clean_name") or "").strip()
        if not clean_name:  # 无 clean_name 无法匹配
            skipped += 1
            continue

        target = alias_index.get(clean_name)
        if target is None:  # 未命中平铺索引，整行新增
            insert_row = dict(row)
            insert_row["aliases"] = format_institution_aliases(row.get("aliases"))  # 新增前规范化 aliases
            to_insert.append(insert_row)
            continue

        update_row = _build_update_row(row, target)  # 命中则更新指定字段与合并 aliases
        if update_row is None:  # 目标 uid 无效时跳过
            skipped += 1
            continue
        to_update.append(update_row)  # 收集待更新行

    return to_insert, to_update, skipped


def _build_update_row(source_row: dict[str, Any], target: TargetInstitutionSnapshot) -> dict[str, Any] | None:
    """构建 trials_institution 更新行。"""
    uid = target.uid.strip()
    if not uid:  # 索引快照缺少 uid 时无法构造 UPDATE
        return None

    return {
        UID_COLUMN: uid,
        "country": source_row.get("country"),
        "province": source_row.get("province"),
        "city": source_row.get("city"),
        "district": source_row.get("district"),
        "address": source_row.get("address"),
        "registration_time": source_row.get("registration_time"),
        "registration_status": source_row.get("registration_status"),
        "aliases": merge_institution_aliases(source_row.get("aliases"), target.aliases),  # 合并源/目标别名后写回
    }


def _register_alias_index_entries(
    alias_index: dict[str, TargetInstitutionSnapshot],
    rows: list[dict[str, Any]],
) -> None:
    """将写入后的 aliases 重新平铺进索引。"""
    for row in rows:  # 遍历本批已写入行，刷新平铺索引
        uid = str(row.get(UID_COLUMN) or "").strip()
        if not uid:  # 无 uid 无法建立索引映射
            continue
        aliases_json = row.get("aliases")
        snapshot = TargetInstitutionSnapshot(uid=uid, aliases=aliases_json if isinstance(aliases_json, str) else None)
        for alias in loads_json_string_list(snapshot.aliases):  # 将合并后的 aliases 重新平铺
            if alias not in alias_index:  # 仅补充新别名键，避免覆盖已有首条映射
                alias_index[alias] = snapshot


def format_institution_aliases(raw: object) -> str | None:
    """规范化源 aliases：去空白、去重，并按 (长度, 字典序) 排序后写入 JSON。

    Args:
        raw: 源表 aliases 字段，通常为 JSON 数组字符串。

    Returns:
        排序后的 JSON 字符串；无有效别名时返回 None。
    """
    items = normalize_string_list(loads_json_string_list(raw))  # 解析并去重别名
    if not items:  # 无有效别名时写 NULL
        return None
    sorted_items = sorted(items, key=lambda x: (len(x), x))  # 短名称优先排列
    return json.dumps(sorted_items, ensure_ascii=False)


def merge_institution_aliases(source_raw: object, target_raw: object) -> str | None:
    """合并源/目标 aliases：去重后按 (长度, 字典序) 排序。

    Args:
        source_raw: 源表 aliases JSON。
        target_raw: 目标表现有 aliases JSON。

    Returns:
        合并排序后的 JSON 字符串；无有效别名时返回 None。
    """
    merged = normalize_string_list(loads_json_string_list(source_raw) + loads_json_string_list(target_raw))  # 合并源/目标别名
    if not merged:  # 合并后无有效别名时写 NULL
        return None
    sorted_items = sorted(merged, key=lambda x: (len(x), x))  # 短名称优先排列
    return json.dumps(sorted_items, ensure_ascii=False)
