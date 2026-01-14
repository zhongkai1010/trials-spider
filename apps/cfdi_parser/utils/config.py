"""
配置读取模块（CFDI 解析版）

提供配置文件读取和解析功能，供 apps/cfdi_parser 使用。
"""

import configparser
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from utils.constants import DEFAULT_PARSER_CONFIG


@dataclass
class ParserConfig:
    """解析配置数据类"""

    html_dir: Path
    database_path: Path
    save_dir: Optional[Path]
    delete_file: bool
    max_workers: Optional[int]
    use_wal_mode: bool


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


def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> ParserConfig:
    """
    从配置文件中提取解析任务相关配置。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        ParserConfig: 解析配置对象
    """
    # 从 [parser] 部分读取解析配置
    if config.has_section("parser"):
        # 处理 html_dir（相对路径转换为绝对路径）
        html_dir_str = config.get("parser", "html_dir", fallback="").strip()
        if html_dir_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            html_dir = (config_dir / html_dir_str).resolve()
        else:
            html_dir = Path("")

        # 处理 save_dir（相对路径转换为绝对路径）
        save_dir_str = config.get("parser", "save_dir", fallback="").strip()
        if save_dir_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            save_dir = (config_dir / save_dir_str).resolve()
        else:
            save_dir = None

        # 处理 delete_file
        delete_file = config.getboolean("parser", "delete_file", fallback=True)

        # 处理 max_workers
        max_workers_str = config.get("parser", "max_workers", fallback="").strip()
        if max_workers_str.lower() in ("none", "null", ""):
            max_workers = None
        else:
            try:
                max_workers = config.getint("parser", "max_workers")
            except (ValueError, configparser.NoOptionError):
                max_workers = None
    else:
        html_dir = Path(DEFAULT_PARSER_CONFIG.get("html_dir", ""))
        save_dir = (
            Path(DEFAULT_PARSER_CONFIG.get("save_dir", ""))
            if DEFAULT_PARSER_CONFIG.get("save_dir")
            else None
        )
        delete_file = DEFAULT_PARSER_CONFIG.get("delete_file", True)
        max_workers = DEFAULT_PARSER_CONFIG.get("max_workers")

    # 从 [database] 部分读取数据库配置
    if config.has_section("database"):
        # 处理 database_path（相对路径转换为绝对路径）
        database_path_str = config.get("database", "database_path", fallback="").strip()
        if database_path_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            database_path = (config_dir / database_path_str).resolve()
        else:
            database_path = Path("")

        use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    else:
        database_path = Path("")
        use_wal_mode = True

    return ParserConfig(
        html_dir=html_dir,
        database_path=database_path,
        save_dir=save_dir,
        delete_file=delete_file,
        max_workers=max_workers,
        use_wal_mode=use_wal_mode,
    )
