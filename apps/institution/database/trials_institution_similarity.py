"""trials_institution_similarity 表：写入相似度结果。"""

from __future__ import annotations

from typing import Any, Iterable, Sequence, cast

from common.database import SQLiteClient, retry_on_database_lock

_TABLE = "trials_institution_similarity"


def ensure_similarity_indexes(db: SQLiteClient) -> None:
    """创建必要索引（若不存在）。"""
    # 用于按来源快速查询/去重分析
    db.execute_and_commit(
        f"CREATE INDEX IF NOT EXISTS idx_{_TABLE}_source_third_party_id ON {_TABLE}(source, third_party_id)"
    )


def insert_similarity_rows(
    db: SQLiteClient,
    rows: Iterable[Sequence[object]],
    *,
    is_sync: int = 0,
) -> int:
    """批量插入相似度结果。

    参数 rows 每项为：
        (source_name,
         source_name_len,
         source_province, source_city, source_district,
         target_name,
         target_name_len,
         target_province, target_city, target_district,
         similarity,
         source,
         third_party_id,
         target_id)
    """
    # SQLiteClient.executemany 的类型签名要求 list[tuple|list|dict]。
    # 这里统一转成 tuple，避免 list[Sequence[object]] 的不兼容类型问题。
    is_sync_value = 1 if int(is_sync) == 1 else 0
    params: list[tuple[object, ...]] = [tuple(r) + (is_sync_value,) for r in rows]
    if not params:
        return 0

    sql = f"""
        INSERT INTO {_TABLE} (
            source_name,
            source_name_len,
            source_province,
            source_city,
            source_district,
            target_name,
            target_name_len,
            target_province,
            target_city,
            target_district,
            similarity,
            source,
            third_party_id,
            target_id,
            is_sync
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    def _op() -> None:
        # 兼容 SQLiteClient.executemany 的类型签名（List[Tuple|List|Dict]），避免类型检查报错
        exec_params = cast(list[list[Any] | tuple[Any, ...] | dict[Any, Any]], params)
        db.executemany(sql, exec_params)
        db.commit()

    retry_on_database_lock(
        _op,
        desc=f"insert_similarity_rows({_TABLE})",
        max_retries=db.config.db_max_retries,
        retry_delay=db.config.db_retry_delay,
    )
    return len(params)


def fetch_followup_deduped_similarity_rows_all(
    db: SQLiteClient,
    *,
    similarity_followup_above: float,
) -> list[dict]:
    """一次性查询待后续处理的 similarity 记录（按 source_name 去重）。

    规则:
    - 过滤 similarity >= similarity_followup_above
    - 过滤 source_province 与 target_province 必须相同（且均非空）
    - 过滤 target_id 非空
    - 同一个 source_name 只保留相似度最高的一条；相似度相同则保留 id 最小的一条

    返回字段:
    - id
    - source_name
    - target_id
    - similarity
    """
    rows = db.query(
        """
        WITH ranked AS (
            SELECT
                id,
                source_name,
                target_id,
                similarity,
                ROW_NUMBER() OVER (
                    PARTITION BY source_name
                    ORDER BY similarity DESC, id ASC
                ) AS rn
            FROM trials_institution_similarity
            WHERE similarity >= ?
              AND TRIM(COALESCE(source_province, '')) != ''
              AND TRIM(COALESCE(target_province, '')) != ''
              AND TRIM(source_province) = TRIM(target_province)
              AND target_id IS NOT NULL
        )
        SELECT
            id,
            source_name,
            target_id,
            similarity
        FROM ranked
        WHERE rn = 1
        ORDER BY similarity DESC, id ASC
        """,
        (similarity_followup_above,),
    )
    return rows if rows else []


def clear_trials_institution_similarity(db: SQLiteClient) -> int:
    """清空 trials_institution_similarity 表并返回删除的行数。"""
    db.execute_and_commit(f"DELETE FROM {_TABLE}")
    rows = db.query("SELECT changes() AS n")
    try:
        return int(rows[0].get("n") or 0) if rows else 0
    except (TypeError, ValueError, KeyError):
        return 0

