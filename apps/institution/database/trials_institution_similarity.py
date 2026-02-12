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
    params: list[tuple[object, ...]] = [tuple(r) for r in rows]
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
            target_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

