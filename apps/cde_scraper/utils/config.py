import configparser
from pathlib import Path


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


def get_thread_max_workers(config: configparser.ConfigParser, default: int = 10) -> int:
    """
    从配置中读取线程池的 max_workers 配置。

    Args:
        config: ConfigParser 对象
        default: 默认线程数

    Returns:
        int: 线程池大小
    """
    if not config.has_section("thread"):
        return default
    return config.getint("thread", "max_workers", fallback=default)
