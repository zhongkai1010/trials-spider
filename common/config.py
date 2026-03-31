import configparser
from pathlib import Path
from typing import Any, Dict


def load_config(config_path: Path, encoding: str = "utf-8") -> configparser.ConfigParser:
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


def parse_config_to_dict(config: configparser.ConfigParser) -> Dict[str, Dict[str, Any]]:
    """将 ConfigParser 对象解析为嵌套字典格式

    自动识别值的类型：
    - 布尔值：true/false, yes/no, 1/0（不区分大小写）
    - 整数：纯数字
    - 浮点数：包含小数点的数字
    - 列表：逗号分隔的值
    - 字符串：其他情况

    Args:
        config: ConfigParser 对象

    Returns:
        嵌套字典，格式为 {'section': {'key': value, ...}, ...}

    Example:
        >>> config = ConfigParser()
        >>> config.read('config.ini')
        >>> result = parse_config_to_dict(config)
        >>> print(result)
        {
            'log': {
                'level': 'INFO',
                'log_dir': 'D:\\projects\\trials-spider\\logs'
            },
            'browser': {
                'headless': True,
                'slow_mo': 100
            }
        }
    """
    result: Dict[str, Dict[str, Any]] = {}

    for section in config.sections():
        section_dict: Dict[str, Any] = {}

        for key in config.options(section):
            value = config.get(section, key)
            section_dict[key] = _parse_value(value)

        result[section] = section_dict

    return result


def _parse_value(value: str) -> Any:
    """解析配置值，自动识别类型

    Args:
        value: 配置值字符串

    Returns:
        解析后的值（布尔值、整数、浮点数、列表或字符串）
    """
    if not value or not value.strip():
        return value

    value = value.strip()

    # 布尔值识别
    if value.lower() in ("true", "yes", "1"):
        return True
    if value.lower() in ("false", "no", "0"):
        return False

    # 整数识别
    try:
        return int(value)
    except ValueError:
        pass

    # 浮点数识别
    try:
        return float(value)
    except ValueError:
        pass

    # 列表识别（逗号分隔）
    if "," in value:
        parts = [part.strip() for part in value.split(",") if part.strip()]
        if len(parts) > 1:
            return parts

    # 字符串
    return value


def load_config_file_to_dict(config_path: Path, encoding: str = "utf-8") -> Dict[str, Dict[str, Any]]:
    """从配置文件路径加载并解析为字典格式

    Args:
        config_path: 配置文件路径（相对路径或绝对路径）

    Returns:
        嵌套字典，格式为 {'section': {'key': value, ...}, ...}

    Example:
        >>> result = load_config_file_to_dict('config.ini')
        >>> print(result)
        {
            'log': {'level': 'INFO', 'log_dir': 'D:\\projects\\trials-spider\\logs'},
            'browser': {'headless': True}
        }
    """
    config = configparser.ConfigParser(interpolation=None)

    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    config.read(config_path, encoding=encoding)

    return parse_config_to_dict(config)
