"""初始化所有 SQLite 数据库 —— 交互式确认后按 ORM 模型创建/校验表结构。

用法::

    python scripts/init_databases.py

流程：
1. 确认数据库存放目录（默认 ``<monorepo>/data/``），回车确认
2. 列出所有待处理数据库，确认后开始
3. 逐库检查：文件是否存在 → 是否重建 → 缺失表补齐 → 字段/索引对齐校验 → 确认后补齐/清理
4. 汇总输出
"""

from __future__ import annotations

import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sqlalchemy import Table, inspect
from sqlalchemy.engine import Engine

try:
    from loguru import logger

    logger.remove()
    logger.add(sys.stderr, level="WARNING")
except ImportError:
    pass

from database import create_tables, init_db
from database.setup.migrate import (
    TableSchemaDiff,
    analyze_schema_diff,
    create_missing_columns,
    create_missing_indexes,
    create_missing_tables,
    drop_extra_columns,
    drop_extra_indexes,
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


def _check_quit(value: str) -> None:
    """检查输入是否为退出指令。

    Args:
        value: 用户输入的原始字符串。
    """
    if value.strip().lower() in ("q", "quit", "exit"):
        print(_c("\n  用户退出", "yellow"))
        sys.exit(0)


def _ask_yes_no(
    prompt: str,
    default: bool = True,
    *,
    suffix: str | None = None,
) -> bool:
    """询问用户 yes/no，输入 Q 退出。

    Args:
        prompt: 提示文字（不含后缀）。
        default: 默认值，True 时回车视为是。
        suffix: 自定义选项说明；为 None 时使用通用「是/否」文案。

    Returns:
        用户选择结果。
    """
    if suffix is None:
        suffix = " [Y 是 / 回车是 / N 否 / Q 退出]: " if default else " [Y 是 / 回车否 / N 否 / Q 退出]: "
    answer = input(prompt + suffix).strip()
    _check_quit(answer)
    answer = answer.lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def _ask_confirm(prompt: str) -> bool:
    """要求用户明确输入 yes 确认，输入 Q 退出。"""
    answer = input(f"{prompt} (输入 yes 确认 / Q 退出): ").strip()
    _check_quit(answer)
    return answer.lower() == "yes"


def _dispose_global_engine() -> None:
    """释放全局引擎，以便删除数据库文件后重新初始化。"""
    eng_mod = sys.modules.get("database.engine")
    if eng_mod is None:
        return
    if eng_mod.engine is not None:
        eng_mod.engine.dispose()
        eng_mod.engine = None
        eng_mod.SessionLocal = None


def _get_existing_table_names(engine: Engine) -> set[str]:
    """获取数据库中已存在的用户表名。"""
    inspector = inspect(engine)
    return {name for name in inspector.get_table_names() if not name.startswith("sqlite_")}


def _column_status_from_diff(diff: TableSchemaDiff) -> str:
    """将表结构差异转为字段状态描述。"""
    if diff.missing_columns and diff.extra_columns:
        return f"缺少列: {', '.join(diff.missing_columns)}; 多余列: {', '.join(diff.extra_columns)}"
    if diff.missing_columns:
        return f"缺少列: {', '.join(diff.missing_columns)}"
    if diff.extra_columns:
        return f"多余列: {', '.join(diff.extra_columns)}"
    return "ok"


def _index_status_from_diff(diff: TableSchemaDiff) -> str:
    """将表结构差异转为索引状态描述。"""
    if diff.missing_indexes and diff.extra_indexes:
        return f"缺少索引: {', '.join(diff.missing_indexes)}; 多余索引: {', '.join(diff.extra_indexes)}"
    if diff.missing_indexes:
        return f"缺少索引: {', '.join(diff.missing_indexes)}"
    if diff.extra_indexes:
        return f"多余索引: {', '.join(diff.extra_indexes)}"
    return "ok"


def _diff_to_status_dicts(diffs: list[TableSchemaDiff]) -> tuple[dict[str, str], dict[str, str]]:
    """将结构差异列表转为字段/索引状态字典。"""
    col_status = {diff.table_name: _column_status_from_diff(diff) for diff in diffs}
    idx_status = {diff.table_name: _index_status_from_diff(diff) for diff in diffs}
    return col_status, idx_status


def _has_schema_issues(diffs: list[TableSchemaDiff]) -> bool:
    """是否存在需用户确认处理的结构差异。"""
    return any(not diff.columns_ok or not diff.indexes_ok for diff in diffs)


# ---------------------------------------------------------------------------
# 逐库处理步骤
# ---------------------------------------------------------------------------


def _print_table_status(
    col_status: dict[str, str],
    idx_status: dict[str, str],
    *,
    show_details: bool = False,
) -> None:
    """以表格形式打印每张表的字段和索引对齐状态。

    Args:
        col_status: 字段对齐状态。
        idx_status: 索引对齐状态。
        show_details: 为 True 时在表格下方输出具体差异说明。
    """
    if not col_status:
        return

    max_name = max(len(name) for name in col_status)
    col_w = 6  # 表头"字段" 2 中文字 ≈ 4 显示宽，留 6 余量
    idx_w = 6

    # 表头（表名居左，字段/索引居中）
    header = f"    {'表名':<{max_name}}  {'字段':^{col_w}}  {'索引':^{idx_w}}"
    print(f"\n{header}")
    print(f"    {'─' * max_name}  {'─' * col_w}  {'─' * idx_w}")

    # 数据行
    for name in sorted(col_status):
        col_info = col_status[name]
        idx_info = idx_status.get(name, "-")

        col_icon = _c(" ok ", "green") if col_info == "ok" else _c(" !! ", "yellow")
        idx_icon = _c(" ok ", "green") if idx_info == "ok" else _c(" !! ", "yellow")

        print(f"    {name:<{max_name}}  {col_icon:^{col_w}}  {idx_icon:^{idx_w}}")

    if show_details:
        has_detail = False
        for name in sorted(col_status):
            col_info = col_status[name]
            idx_info = idx_status.get(name, "-")
            if col_info == "ok" and idx_info == "ok":
                continue
            has_detail = True
            print(f"\n    {_c(name, 'cyan')}")
            if col_info != "ok":
                print(f"      字段: {col_info}")
            if idx_info not in ("ok", "-"):
                print(f"      索引: {idx_info}")
        if has_detail:
            print()


def _offer_schema_fixes(
    engine: Engine,
    tables: list[Table],
    diffs: list[TableSchemaDiff],
) -> None:
    """根据结构差异逐项询问用户，确认后执行补齐或清理。

    处理流程：
    1. 统计缺少/多余列与索引。
    2. 依次询问是否补齐缺少项、是否删除多余项（删除操作需二次确认）。
    3. 若有变更则重新检查并输出结果。
    """
    if not _has_schema_issues(diffs):
        return

    print(f"\n  {_c('发现结构差异，请确认是否处理：', 'yellow')}")

    has_missing_cols = any(diff.missing_columns for diff in diffs)
    has_extra_cols = any(diff.extra_columns for diff in diffs)
    has_missing_idx = any(diff.missing_indexes for diff in diffs)
    has_extra_idx = any(diff.extra_indexes for diff in diffs)
    changed = False

    if has_missing_cols and _ask_yes_no(f"  {_c('是否补齐缺少的列？', 'yellow')}", default=True):
        applied = create_missing_columns(engine, tables)
        if applied:
            print(f"  {_c('已补齐列:', 'green')} {', '.join(applied)}")
        changed = True

    if has_missing_idx and _ask_yes_no(f"  {_c('是否补齐缺少的索引？', 'yellow')}", default=True):
        create_missing_indexes(engine, tables)
        print(f"  {_c('已补齐缺失索引', 'green')}")
        changed = True

    if has_extra_idx and _ask_yes_no(f"  {_c('是否删除多余的索引？', 'yellow')}", default=False):
        if _ask_confirm(f"  {_c('确认删除多余索引', 'red')}"):
            dropped = drop_extra_indexes(engine, tables)
            if dropped:
                print(f"  {_c('已删除索引:', 'green')} {', '.join(dropped)}")
            changed = True
        else:
            print(f"  {_c('已取消删除多余索引', 'dim')}")

    if has_extra_cols and _ask_yes_no(f"  {_c('是否删除多余的列？', 'yellow')}", default=False):
        if _ask_confirm(f"  {_c('确认删除多余列', 'red')}"):
            dropped = drop_extra_columns(engine, tables)
            if dropped:
                print(f"  {_c('已删除列:', 'green')} {', '.join(dropped)}")
            changed = True
        else:
            print(f"  {_c('已取消删除多余列', 'dim')}")

    if not changed:
        print(f"  {_c('未执行结构修复', 'dim')}")
        return

    print(f"\n  {_c('修复后重新检查:', 'bold')}")
    col_status, idx_status = _diff_to_status_dicts(analyze_schema_diff(engine, tables))
    _print_table_status(col_status, idx_status, show_details=True)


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
    print(f"\n{_c('=' * 60, 'bold')}")
    print(f"  {_c(f'[{step_num}/{total}]', 'dim')} {_c(db_basename, 'cyan')}")
    print(f"{_c('=' * 60, 'bold')}")

    file_exists = db_path.exists()

    if not file_exists:
        print(f"  {_c('文件不存在，将创建新库', 'yellow')}")
        _create_all_tables(str(db_path), modules)
        return

    # 文件存在 → 询问用户（默认保留现有库，进入检查模式）
    print(f"  {_c('文件已存在', 'green')}: {db_path}")
    if _ask_yes_no(
        f"  {_c('是否删除并重建？', 'yellow')}",
        default=False,
        suffix=" [Y 删除并重建 / 回车保留并检查 / Q 退出]: ",
    ):
        if _ask_confirm(f"  {_c('确认删除', 'red')} {db_path}"):
            _dispose_global_engine()
            db_path.unlink()
            print(f"  {_c('已删除', 'yellow')}: {db_path.name}")
            _create_all_tables(str(db_path), modules)
            return
        else:
            print(f"  {_c('已取消删除，进入检查模式', 'yellow')}")

    # 检查模式：初始化引擎，检验表结构
    _dispose_global_engine()
    db_cfg = _db_config_for(str(db_path))
    init_db(db_cfg)

    from database.engine import engine as _current_engine

    assert _current_engine is not None
    tables = get_tables_for_modules(modules)
    existing_tables = _get_existing_table_names(_current_engine)
    expected_tables = {t.name for t in tables}
    missing_tables = expected_tables - existing_tables

    # 补齐缺失表
    if missing_tables:
        print(f"  {_c('缺少表:', 'yellow')} {', '.join(sorted(missing_tables))}")
        if _ask_yes_no(f"  {_c('是否补齐缺少的表？', 'yellow')}", default=True):
            create_missing_tables(_current_engine, tables)
            print(f"  {_c('已补齐缺失表', 'green')}")
        else:
            print(f"  {_c('已跳过补齐缺失表', 'dim')}")

    # 结构对齐检查（列/索引差异需用户确认后再处理）
    diffs = analyze_schema_diff(_current_engine, tables)
    col_status, idx_status = _diff_to_status_dicts(diffs)
    _print_table_status(col_status, idx_status, show_details=_has_schema_issues(diffs))
    _offer_schema_fixes(_current_engine, tables, diffs)


def _create_all_tables(db_path: str, modules: tuple[str, ...]) -> None:
    """创建全部表（用于新库或重建场景）。

    Args:
        db_path: 数据库文件路径。
        modules: 模型子模块名。
    """
    db_cfg = _db_config_for(db_path)
    init_db(db_cfg)

    create_tables(modules=modules)

    from database.engine import engine as _current_engine

    assert _current_engine is not None
    tables = get_tables_for_modules(modules)
    diffs = analyze_schema_diff(_current_engine, tables)
    col_status, idx_status = _diff_to_status_dicts(diffs)
    _print_table_status(col_status, idx_status, show_details=_has_schema_issues(diffs))


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------


def main() -> None:
    """脚本入口。"""
    db_list = list(DB_BASENAME_TO_MODULES.items())
    total_steps = len(db_list) + 1

    print(_c("\n" + "=" * 60, "bold"))
    print(_c("  SQLite 数据库初始化", "bold"))
    print(_c("=" * 60, "bold"))

    default_dir = str((_PROJECT_ROOT.parent / "data").resolve())
    user_input = input(
        f"\n  {_c('数据目录', 'cyan')} [{_c(default_dir, 'dim')} 回车确认 / Q 退出]: "
    ).strip()
    _check_quit(user_input)

    data_dir = Path(user_input) if user_input else Path(default_dir)
    data_dir = data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    print(f"  {_c('→', 'green')} {data_dir}\n")

    print(_c("将处理以下数据库:", "bold"))
    for i, (name, _mods) in enumerate(db_list, 1):
        print(f"  {i:2}. {_c(name, 'cyan')}")
    print()

    if not _ask_yes_no(f"  {_c('就开始吧？', 'yellow')}", default=True):
        print(_c("\n  已取消", "red"))
        return

    # 逐库处理
    for i, (db_basename, modules) in enumerate(db_list, 1):
        _step_check_database(db_basename, modules, data_dir, step_num=i + 1, total=total_steps)

    # 汇总
    print(_c("\n全部完成", "green"))

    db_files = sorted(data_dir.glob("*.db"))
    if db_files:
        print(_c(f"data 目录共 {len(db_files)} 个 .db 文件:", "dim"))
        for f in db_files:
            size_kb = f.stat().st_size / 1024
            print(f"  {_c(f.name, 'cyan')}  ({size_kb:.1f} KB)")
    print()


if __name__ == "__main__":
    main()
