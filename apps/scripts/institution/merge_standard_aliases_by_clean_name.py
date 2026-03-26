"""按 `clean_name` 合并 trials_standard_institutions 的 aliases.

脚本执行流程:
1) 连接固定数据库: `data/spider-trials.db`
2) 在 `trials_standard_institutions` 中找出重复 `clean_name` 组 (count > 1)
3) 遍历每个重复组:
   - 以 `id` 最小的那条为基准行
   - 合并组内所有行的 `aliases` (JSON 数组字符串解析后合并去重, 保序)
   - 更新基准行 `aliases`
   - 删除同组内其余重复行

脚本不依赖配置文件, 不接收 CLI 参数.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from common.tqdm import create_tqdm


def _parse_aliases(aliases_raw: Any) -> list[str]:
    """把 aliases 字符串解析为 list[str].

    注意: 本函数只做当前字段解析, 去重逻辑在 `_merge_aliases_preserve_order` 中完成.
    """
    if aliases_raw is None:
        return []
    if isinstance(aliases_raw, (bytes, bytearray)):
        aliases_raw = aliases_raw.decode("utf-8", errors="ignore")

    if not isinstance(aliases_raw, str):
        # 非预期类型: 兜底返回空列表.
        return []

    s = aliases_raw.strip()
    if not s:
        return []

    try:
        parsed = json.loads(s)
    except Exception:
        # JSON 解析失败: 兜底返回空列表.
        return []

    if not isinstance(parsed, list):
        return []

    result: list[str] = []
    for x in parsed:
        if isinstance(x, str):
            v = x.strip()
            if v:
                result.append(v)
    return result


def _merge_aliases_preserve_order(base: list[str], others: list[str]) -> list[str]:
    """合并 aliases 并去重, 保序.

    以 base 为起点, 再按 others 顺序追加; 若已出现过则跳过.
    """
    seen: set[str] = set()
    merged: list[str] = []

    for x in base + others:
        if x in seen:
            continue
        seen.add(x)
        merged.append(x)

    return merged


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    logger = logging.getLogger("merge_standard_aliases_by_clean_name")

    repo_root = Path(__file__).resolve().parents[3]
    db_path = repo_root / "data" / "spider-trials.db"
    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")

    logger.info("DB path: %s", db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        clean_names_sql = """
            SELECT clean_name, COUNT(*) AS cnt
            FROM trials_standard_institutions
            WHERE clean_name IS NOT NULL AND TRIM(clean_name) != ''
            GROUP BY clean_name
            HAVING COUNT(*) > 1
            ORDER BY cnt DESC, clean_name ASC
        """
        cursor.execute(clean_names_sql)
        dup_groups = cursor.fetchall()

        groups_total = len(dup_groups)
        logger.info("Duplicate clean_name groups (cnt > 1): %d", groups_total)
        if groups_total == 0:
            return

        pbar = create_tqdm(
            total=groups_total,
            desc="合并 aliases",
            unit="组",
            ncols=120,
            leave=True,
            position=0,
        )
        try:
            for g in dup_groups:
                clean_name = str(g["clean_name"]).strip()

                cursor.execute(
                    """
                    SELECT id, aliases
                    FROM trials_standard_institutions
                    WHERE clean_name = ?
                    ORDER BY id ASC
                    """,
                    (clean_name,),
                )
                rows = cursor.fetchall()
                if not rows or len(rows) <= 1:
                    # 异常兜底: 理论上不会进入这里.
                    pbar.update(1)
                    continue

                # 关键点: 选取基准行 (id 最小).
                base_id = int(rows[0]["id"])
                base_aliases = _parse_aliases(rows[0]["aliases"])

                other_aliases: list[str] = []
                for r in rows[1:]:
                    other_aliases.extend(_parse_aliases(r["aliases"]))

                # 关键点: 合并并去重 aliases (保序).
                merged_aliases = _merge_aliases_preserve_order(
                    base_aliases, other_aliases
                )
                merged_aliases_json = json.dumps(merged_aliases, ensure_ascii=False)

                # Update base row and delete the rest of this clean_name group.
                # 关键点: 更新基准行 aliases, 再删除其余重复行.
                cursor.execute(
                    """
                    UPDATE trials_standard_institutions
                    SET aliases = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (merged_aliases_json, base_id),
                )
                cursor.execute(
                    """
                    DELETE FROM trials_standard_institutions
                    WHERE clean_name = ? AND id != ?
                    """,
                    (clean_name, base_id),
                )

                pbar.update(1)

            conn.commit()
        except Exception:
            # 关键点: 任意异常回滚本次合并, 防止出现部分写入.
            conn.rollback()
            raise
        finally:
            pbar.close()
    finally:
        # 退出前关闭数据库连接.
        conn.close()


if __name__ == "__main__":
    main()

