import configparser
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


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


@dataclass(frozen=True)
class ParserConfig:
    parser_dir: Path
    database_path: Path
    create_if_not_exists: bool
    use_wal_mode: bool
    delete_source_file: bool
    save_path: Optional[Path]
    max_workers: Optional[int]


DEFAULT_PARSER_CONFIG = ParserConfig(
    parser_dir=Path(""),
    database_path=Path(""),
    create_if_not_exists=True,
    use_wal_mode=True,
    delete_source_file=False,
    save_path=None,
    max_workers=None,
)


def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> ParserConfig:
    """
    从配置文件中提取解析任务相关配置。

    根据 config.ini 文件结构，从以下部分读取配置：
    - [parser] - parser_dir, database_path, create_if_not_exists, use_wal_mode, delete_source_file, save_path, max_workers

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        ParserConfig: 解析任务配置
    """
    if not config.has_section("parser"):
        return DEFAULT_PARSER_CONFIG

    config_dir = config_path.parent if config_path else Path.cwd()

    parser_dir_str = config.get("parser", "parser_dir", fallback="").strip()
    parser_dir = (config_dir / parser_dir_str).resolve() if parser_dir_str else Path("")

    database_path_str = config.get("parser", "database_path", fallback="").strip()
    database_path = (
        (config_dir / database_path_str).resolve() if database_path_str else Path("")
    )

    create_if_not_exists = config.getboolean(
        "parser",
        "create_if_not_exists",
        fallback=DEFAULT_PARSER_CONFIG.create_if_not_exists,
    )
    use_wal_mode = config.getboolean(
        "parser", "use_wal_mode", fallback=DEFAULT_PARSER_CONFIG.use_wal_mode
    )
    delete_source_file = config.getboolean(
        "parser",
        "delete_source_file",
        fallback=DEFAULT_PARSER_CONFIG.delete_source_file,
    )

    save_path_str = config.get("parser", "save_path", fallback="").strip()
    save_path = (config_dir / save_path_str).resolve() if save_path_str else None

    max_workers_str = config.get("parser", "max_workers", fallback="").strip()
    max_workers = config.getint("parser", "max_workers") if max_workers_str else None

    return ParserConfig(
        parser_dir=parser_dir,
        database_path=database_path,
        create_if_not_exists=create_if_not_exists,
        use_wal_mode=use_wal_mode,
        delete_source_file=delete_source_file,
        save_path=save_path,
        max_workers=max_workers,
    )
