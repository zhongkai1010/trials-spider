import configparser
from pathlib import Path
from typing import Dict, Optional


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


# TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
# TODO #23: 配置验证不足 - 添加配置验证，确保配置值合理
# TODO #24: 配置默认值分散 - 集中管理默认配置
def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> Dict:
    """
    从配置文件中提取解析任务相关配置。

    根据 config.ini 文件结构，从以下部分读取配置：
    - [parser] - parser_dir, database_path, create_if_not_exists, use_wal_mode, delete_source_file, save_path, max_workers

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 解析任务配置字典
    """
    parser_config = {}

    # 从 [parser] 部分读取解析配置
    if config.has_section("parser"):
        # 处理 parser_dir（相对路径转换为绝对路径）
        parser_dir_str = config.get("parser", "parser_dir", fallback="").strip()
        if parser_dir_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            parser_dir = (config_dir / parser_dir_str).resolve()
        else:
            parser_dir = Path("")
        parser_config["parser_dir"] = parser_dir

        # 处理 database_path（相对路径转换为绝对路径）
        database_path_str = config.get("parser", "database_path", fallback="").strip()
        if database_path_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            database_path = (config_dir / database_path_str).resolve()
        else:
            database_path = Path("")
        parser_config["database_path"] = database_path

        parser_config["create_if_not_exists"] = config.getboolean(
            "parser", "create_if_not_exists", fallback=True
        )
        parser_config["use_wal_mode"] = config.getboolean(
            "parser", "use_wal_mode", fallback=True
        )
        parser_config["delete_source_file"] = config.getboolean(
            "parser", "delete_source_file", fallback=False
        )

        # 处理 save_path（相对路径转换为绝对路径）
        save_path_str = config.get("parser", "save_path", fallback="").strip()
        if save_path_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            save_path = (config_dir / save_path_str).resolve()
        else:
            save_path = None
        parser_config["save_path"] = save_path

        # max_workers 可能为 None（表示自动设置）
        max_workers_str = config.get("parser", "max_workers", fallback="").strip()
        if max_workers_str:
            parser_config["max_workers"] = config.getint("parser", "max_workers")
        else:
            parser_config["max_workers"] = None
    else:
        # 默认解析配置
        parser_config["parser_dir"] = Path("")
        parser_config["database_path"] = Path("")
        parser_config["create_if_not_exists"] = True
        parser_config["use_wal_mode"] = True
        parser_config["delete_source_file"] = False
        parser_config["save_path"] = None
        parser_config["max_workers"] = None

    return parser_config
