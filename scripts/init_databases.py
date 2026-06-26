"""初始化所有 SQLite 数据库 —— 交互式确认后按 ORM 模型创建/校验表结构。

用法::

    python scripts/init_databases.py

流程：
1. 确认数据库存放目录（默认 ``<monorepo>/data/``），回车确认
2. 列出所有待处理数据库，确认后开始
3. 逐库检查：文件是否存在 → 是否重建 → 缺失表/索引补齐 → 字段/索引对齐校验
4. 汇总输出
"""

from __future__ import annotations

import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sqlalchemy import inspect
from sqlalchemy.engine import Engine

try:
    from loguru import logger

    logger.remove()
    logger.add(sys.stderr, level="WARNING")
except ImportError:
    pass

from database import create_tables, init_db
from database.setup.migrate import (
    create_missing_indexes,
    create_missing_tables,
)
from database.setup.registry import DB_BASENAME_TO_MODULES, get_tables_for_modules
from database.types import DatabaseConfig

# ---------------------------------------------------------------------------
# ANSI 颜色
# ---------------------------------------------------------------------------

_C = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "red": "\033[91m",
    "green": "\033[92m",
    "yellow": "\033[93m",
    "cyan": "\033[96m",
}


def _c(text: str, color: str) -> str:
    """给文本包裹 ANSI 颜色。

    Args:
        text: 文本内容。
        color: 颜色键名（见 ``_C``）。

    Returns:
        带颜色码的字符串。
    """
    return f"{_C.get(color, '')}{text}{_C['reset']}"


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------


def _db_config_for(db_path: str) -> DatabaseConfig:
    """为单个数据库路径创建配置。"""
    return DatabaseConfig(
        database_path=db_path,
        create_if_not_exists=True,
        use_wal_mode=True,
        busy_timeout_ms=30000,
    )


def _ask_yes_no(prompt: str, default: bool = True) -> bool:
    """询问用户 yes/no。

    Args:
        prompt: 提示文字（不含 Y/n 后缀）。
        default: 默认值，True 对应 Y，False 对应 N。

    Returns:
        用户选择结果。
    """
    suffix = " [Y/n]: " if default else " [y/N]: "
    answer = input(prompt + suffix).strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def _ask_confirm(prompt: str) -> bool:
    """要求用户明确输入 yes 确认（无默认值）。"""
    answer = input(f"{prompt} (输入 yes 确认): ").strip().lower()
    return answer == "yes"


def _dispose_global_engine() -> None:
    """释放全局引擎，以便删除数据库文件后重新初始化。"""
    import database.engine as eng_mod

    if eng_mod.engine is not None:
        eng_mod.engine.dispose()
        eng_mod.engine = None
        eng_mod.SessionLocal = None


def _get_existing_table_names(engine: Engine) -> set[str]:
    """获取数据库中已存在的用户表名。"""
    inspector = inspect(engine)
    return {name for name in inspector.get_table_names() if not name.startswith("sqlite_")}


def _check_column_alignment(engine: Engine, module_names: tuple[str, ...]) -> list[str]:
    """检查库中已有表与 ORM 模型的列是否对齐。

    Args:
        engine: 数据库引擎。
        module_names: 模型子模块名。

    Returns:
        差异描述列表（空列表表示完全对齐）。
    """
    inspector = inspect(engine)
    tables = get_tables_for_modules(module_names)
    issues: list[str] = []

    for table in tables:
        if not inspector.has_table(table.name):
            continue
        model_columns = {col.name for col in table.columns}
        db_columns = {col["name"] for col in inspector.get_columns(table.name)}
        missing = model_columns - db_columns
        extra = db_columns - model_columns
        if missing:
            issues.append(f"       表 {_c(table.name, 'cyan')} 缺少列: {', '.join(sorted(missing))}")
        if extra:
            issues.append(f"       表 {_c(table.name, 'cyan')} 多余列: {', '.join(sorted(extra))}")

    return issues


def _check_index_alignment(engine: Engine, module_names: tuple[str, ...]) -> list[str]:
    """检查库中已有表与 ORM 模型的索引是否对齐。

    Args:
        engine: 数据库引擎。
        module_names: 模型子模块名。

    Returns:
        差异描述列表（空列表表示完全对齐）。
    """
    from database.setup.migrate import _actual_index_names, _expected_index_names

    inspector = inspect(engine)
    tables = get_tables_for_modules(module_names)
    issues: list[str] = []

    for table in tables:
        if not inspector.has_table(table.name):
            continue
        expected = _expected_index_names(table)
        actual = _actual_index_names(engine, table.name)
        missing = expected - actual
        extra = actual - expected
        if missing:
            issues.append(f"       表 {_c(table.name, 'cyan')} 缺少索引: {', '.join(sorted(missing))}")
        if extra:
            issues.append(f"       表 {_c(table.name, 'cyan')} 多余索引: {', '.join(sorted(extra))}")

    return issues


# ---------------------------------------------------------------------------
# 逐库处理步骤
# ---------------------------------------------------------------------------


def _step_check_database(
    db_basename: str,
    modules: tuple[str, ...],
    data_dir: Path,
    step_num: int,
    total: int,
) -> None:
    """处理单个数据库的检查与创建。

    Args:
        db_basename: 数据库文件名。
        modules: 对应的 models 子模块名。
        data_dir: 数据目录。
        step_num: 当前步骤号。
        total: 总步骤数。
    """
    db_path = data_dir / db_basename
    print(f"\n{_c('─' * 60, 'dim')}")
    print(f"  {_c(f'步骤 {step_num}/{total}', 'bold')}  {_c(db_basename, 'cyan')}")
    print(f"  {_c('路径:', 'dim')} {db_path}")
    print(f"  {_c('模型模块:', 'dim')} {', '.join(modules)}")

    file_exists = db_path.exists()

    if not file_exists:
        # 文件不存在 → 直接创建
        print(f"  {_c('状态:', 'dim')} 文件不存在，将创建新库")
        _create_all_tables(str(db_path), modules)
        return

    # 文件存在 → 询问用户
    print(f"  {_c('状态:', 'dim')} 文件已存在")
    if _ask_yes_no(f"  {_c('是否删除现有文件并重新创建所有表？', 'yellow')}", default=False):
        if _ask_confirm(f"  {_c('确认删除', 'red')} {db_path}"):
            _dispose_global_engine()
            db_path.unlink()
            print(f"  {_c('已删除', 'yellow')}: {db_path.name}")
            _create_all_tables(str(db_path), modules)
            return
        else:
            print(f"  {_c('已取消删除，改为检查模式', 'yellow')}")

    # 检查模式：初始化引擎，检验表结构
    _dispose_global_engine()
    db_cfg = _db_config_for(str(db_path))
    init_db(db_cfg)
    print(f"  {_c('引擎已连接', 'green')}")

    # 检查缺失表
    from database.engine import engine as _current_engine

    assert _current_engine is not None
    tables = get_tables_for_modules(modules)
    existing_tables = _get_existing_table_names(_current_engine)
    expected_tables = {t.name for t in tables}
    missing_tables = expected_tables - existing_tables

    if missing_tables:
        print(f"  {_c('缺少表:', 'yellow')} {', '.join(sorted(missing_tables))}")
        create_missing_tables(_current_engine, tables)
        print(f"  {_c('已补齐缺失表', 'green')}")
    else:
        print(f"  {_c('所有表已存在', 'green')}")

    # 补齐缺失索引
    create_missing_indexes(_current_engine, tables)

    # 检查列对齐
    col_issues = _check_column_alignment(_current_engine, modules)
    idx_issues = _check_index_alignment(_current_engine, modules)

    if col_issues:
        print(f"  {_c('列对齐问题:', 'yellow')}")
        for issue in col_issues:
            print(issue)
    else:
        print(f"  {_c('列结构对齐', 'green')}")

    if idx_issues:
        print(f"  {_c('索引对齐问题:', 'yellow')}")
        for issue in idx_issues:
            print(issue)
    else:
        print(f"  {_c('索引结构对齐', 'green')}")


def _create_all_tables(db_path: str, modules: tuple[str, ...]) -> None:
    """创建全部表（用于新库或重建场景）。

    Args:
        db_path: 数据库文件路径。
        modules: 模型子模块名。
    """
    db_cfg = _db_config_for(db_path)
    init_db(db_cfg)
    print(f"  {_c('创建表中...', 'dim')}")

    create_tables(modules=modules)

    from database.engine import engine as _current_engine

    assert _current_engine is not None
    expected = len(get_tables_for_modules(modules))
    created = _get_existing_table_names(_current_engine)
    print(f"  {_c(f'已创建 {len(created)}/{expected} 张表', 'green')}")


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def main() -> None:
    """脚本入口。"""
    db_list = list(DB_BASENAME_TO_MODULES.items())
    total_steps = len(db_list) + 1

    # 步骤1: 确认数据目录
    print(_c("\n" + "=" * 60, "bold"))
    print(_c("  SQLite 数据库初始化工具", "bold"))
    print(_c("=" * 60, "bold"))
    print(f"\n  {_c(f'步骤 1/{total_steps}', 'bold')}  {_c('确认数据库存放目录', 'cyan')}")

    default_dir = str((_PROJECT_ROOT.parent / "data").resolve())
    user_input = input(f"\n  {_c('数据库存放目录', 'cyan')} [{_c(default_dir, 'dim')}]: ").strip()

    data_dir = Path(user_input) if user_input else Path(default_dir)
    data_dir = data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    print(f"  {_c('数据目录:', 'green')} {data_dir}\n")

    # 列出将处理的数据库
    print(_c("  将处理以下数据库:", "bold"))
    for i, (name, _mods) in enumerate(db_list, 1):
        print(f"    {i:2}. {_c(name, 'cyan')}")
    print()

    if not _ask_yes_no(f"  {_c('确认开始初始化？', 'yellow')}", default=True):
        print(_c("\n  已取消", "red"))
        return

    # 逐库处理
    for i, (db_basename, modules) in enumerate(db_list, 1):
        _step_check_database(db_basename, modules, data_dir, step_num=i + 1, total=total_steps)

    # 汇总
    print(_c("\n" + "=" * 60, "bold"))
    print(_c("  所有数据库检查完成", "bold"))
    print(_c("=" * 60, "bold"))

    db_files = sorted(data_dir.glob("*.db"))
    if db_files:
        print(_c(f"\n  数据库文件列表 ({len(db_files)} 个):", "dim"))
        for f in db_files:
            size_kb = f.stat().st_size / 1024
            print(f"    {_c(f.name, 'cyan')}  ({size_kb:.1f} KB)")
    print()


if __name__ == "__main__":
    main()
