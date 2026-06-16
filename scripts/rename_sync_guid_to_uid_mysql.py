"""将 MySQL 库中 sync_guid 列重命名为 uid（trials-web-api）。"""

from __future__ import annotations

import sys
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[2]
WEB_API = ROOT.parent / "trials-web-api"


def _load_database_url() -> dict:
    import os
    from dotenv import load_dotenv

    load_dotenv(WEB_API / ".env")
    url = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:123456@127.0.0.1:33061/trials-web-api?charset=utf8mb4",
    )
    # mysql+pymysql://user:pass@host:port/db?...
    body = url.split("://", 1)[1]
    auth_host, db_part = body.rsplit("/", 1)
    database = db_part.split("?", 1)[0]
    user_pass, host_port = auth_host.split("@", 1)
    user, password = user_pass.split(":", 1)
    host, port = host_port.split(":", 1)
    return {
        "host": host,
        "port": int(port),
        "user": user,
        "password": password,
        "database": database,
        "charset": "utf8mb4",
    }


def main() -> int:
    cfg = _load_database_url()
    conn = pymysql.connect(**cfg)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT TABLE_NAME
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = %s AND COLUMN_NAME = 'sync_guid'
                ORDER BY TABLE_NAME
                """,
                (cfg["database"],),
            )
            tables = [row[0] for row in cur.fetchall()]

        if not tables:
            print("无 sync_guid 列需要迁移")
            return 0

        renamed = 0
        with conn.cursor() as cur:
            for table in tables:
                cur.execute(
                    f"ALTER TABLE `{table}` CHANGE COLUMN `sync_guid` `uid` "
                    "VARCHAR(36) NOT NULL COMMENT '唯一标识'"
                )
                print(f"  {table}.sync_guid -> uid")
                renamed += 1
        conn.commit()
        print(f"完成，共重命名 {renamed} 个列。")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
