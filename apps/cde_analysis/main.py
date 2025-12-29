import os
import sys
from pathlib import Path


# 将项目根目录加入 sys.path，便于导入 common 包
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402
from common.sqlite import SQLiteClient
from utils.sponsors import batch_process_sponsors
from utils.institutions import batch_process_institutions
from utils.investigators import batch_process_investigators

DEFAULT_DB_PATH = Path(_project_root) / "data" / "database.db"


def format_section_title(title: str, char: str = "=", padding: int = 4) -> str:
    """格式化章节标题

    Args:
        title: 标题文本
        char: 装饰字符，默认为 "="
        padding: 每侧填充字符数，默认为 4

    Returns:
        str: 格式化后的标题字符串

    示例:
        >>> format_section_title("申办方名称")
        '====申办方名称===='
    """
    return f"{char * padding}{title}{char * padding}"


def main():
    db = SQLiteClient(DEFAULT_DB_PATH)
    db.execute(
        "SELECT * FROM cde_trials order by registration_number desc LIMIT 10000000"
    )
    rows = db.fetchall()

    for row in rows:
        row_dict = dict(row)
        batch_process_sponsors(db, row_dict)
        batch_process_institutions(db, row_dict)
        batch_process_investigators(db, row_dict)

    db.close()


if __name__ == "__main__":
    main()
