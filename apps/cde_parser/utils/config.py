import configparser
from pathlib import Path

from utils.constants import ParserConfig


def load_config(
    config_path: Path, encoding: str = "utf-8"
) -> configparser.ConfigParser:
    """
    读取 INI 配置文件并返回 ConfigParser 对象。

    Args:
        config_path: 配置文件路径（Path 对象）
        encoding: 文件编码，默认 utf-8

    Returns:
        configparser.ConfigParser: 已加载配置的对象

    Raises:
        FileNotFoundError: 当配置文件不存在时抛出
    """
    config = configparser.ConfigParser(interpolation=None)

    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    config.read(config_path, encoding=encoding)
    return config


def build_parser_config(config: configparser.ConfigParser) -> ParserConfig:
    """
    从 ConfigParser 构建解析配置字典。

    拆分为 files/database/process 三个节点：
    - [files]    : parser_dir, save_dir, delete_source_file
    - [database] : database_path, create_if_not_exists, use_wal_mode
    - [process]  : max_workers, sort_by, sort_order
    """
    parser_dir_str = config.get("files", "parser_dir", fallback="")
    save_dir_str = config.get("files", "save_dir", fallback="")
    delete_source_file = config.getboolean(
        "files", "delete_source_file", fallback=False
    )

    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)

    max_workers = config.getint("process", "max_workers", fallback=0)
    sort_by = config.get("process", "sort_by", fallback="name")
    sort_order = config.get("process", "sort_order", fallback="asc")

    parser_dir = Path(parser_dir_str) if parser_dir_str else None
    database_path = Path(database_path_str) if database_path_str else None
    save_dir = Path(save_dir_str) if save_dir_str else None

    # 构建配置字典，注意 TypedDict 允许 None 值（total=False）
    config_dict: ParserConfig = {}
    if parser_dir is not None:
        config_dict["parser_dir"] = parser_dir
    if database_path is not None:
        config_dict["database_path"] = database_path
    if save_dir is not None:
        config_dict["save_dir"] = save_dir
    config_dict["delete_source_file"] = delete_source_file
    config_dict["create_if_not_exists"] = create_if_not_exists
    config_dict["use_wal_mode"] = use_wal_mode
    config_dict["max_workers"] = max_workers
    config_dict["sort_by"] = sort_by
    config_dict["sort_order"] = sort_order
    return config_dict


def validate_parser_config(config: ParserConfig) -> None:
    """
    验证解析器配置的有效性。

    Args:
        config: 解析器配置字典

    Raises:
        ValueError: 如果配置无效
    """
    if config.get("parser_dir") is None:
        raise ValueError("配置错误: parser_dir 不能为空")
    if config.get("database_path") is None:
        raise ValueError("配置错误: database_path 不能为空")

    max_workers = config.get("max_workers", 1)
    if max_workers < 1:
        raise ValueError(f"配置错误: max_workers 必须大于 0，当前值: {max_workers}")

    sort_by = config.get("sort_by", "name")
    valid_sort_by = ("name", "mtime", "size", "none")
    if sort_by not in valid_sort_by:
        raise ValueError(
            f"配置错误: sort_by 必须是 {valid_sort_by} 之一，当前值: {sort_by}"
        )

    sort_order = config.get("sort_order", "asc")
    valid_sort_order = ("asc", "desc")
    if sort_order not in valid_sort_order:
        raise ValueError(
            f"配置错误: sort_order 必须是 {valid_sort_order} 之一，当前值: {sort_order}"
        )
