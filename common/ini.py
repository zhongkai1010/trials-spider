"""INI 配置文件处理工具模块

提供 INI 配置文件的读取、写入、类型转换等功能。
支持读取、写入、验证配置文件，并提供便捷的类型转换方法。
"""

import configparser
from pathlib import Path
from typing import Any, Dict, List, Optional, Union


class IniConfig:
    """INI 配置文件处理类

    提供 INI 配置文件的读取、写入、类型转换等功能。
    """

    def __init__(self, config_path: Union[str, Path], encoding: str = "utf-8"):
        """
        初始化配置文件对象

        Args:
            config_path: 配置文件路径（相对路径或绝对路径）
            encoding: 文件编码，默认 utf-8
        """
        self.config_path = Path(config_path)
        self.encoding = encoding
        self.config = configparser.ConfigParser()

        # 如果配置文件存在，读取它
        if self.config_path.exists():
            self.config.read(self.config_path, encoding=self.encoding)
        else:
            # 如果文件不存在，创建空的配置对象
            # 确保 ConfigParser 区分大小写
            self.config = configparser.ConfigParser()
            # 默认情况下，ConfigParser 会将键名转换为小写
            # 我们可以通过自定义选项来保留原始大小写

    def reload(self) -> bool:
        """
        重新加载配置文件

        Returns:
            bool: 是否成功重新加载
        """
        try:
            if self.config_path.exists():
                self.config.read(self.config_path, encoding=self.encoding)
                return True
            return False
        except Exception:
            return False

    def get(
        self,
        section: str,
        option: str,
        default: Optional[str] = None,
        fallback: Optional[str] = None,
    ) -> str:
        """
        获取配置项（字符串类型）

        Args:
            section: 配置节名称
            option: 配置项名称
            default: 默认值（如果配置项不存在）
            fallback: 备用默认值（如果 default 也未设置）

        Returns:
            str: 配置项的值

        Raises:
            configparser.NoSectionError: 如果节不存在且 default 为 None
            configparser.NoOptionError: 如果选项不存在且 default 为 None
        """
        if default is not None:
            fallback = default
        try:
            if fallback is not None:
                return self.config.get(section, option, fallback=fallback)
            else:
                return self.config.get(section, option)
        except (configparser.NoSectionError, configparser.NoOptionError):
            if fallback is not None:
                return fallback
            raise

    def getint(
        self,
        section: str,
        option: str,
        default: Optional[int] = None,
        fallback: Optional[int] = None,
    ) -> int:
        """
        获取配置项（整数类型）

        Args:
            section: 配置节名称
            option: 配置项名称
            default: 默认值（如果配置项不存在）
            fallback: 备用默认值（如果 default 也未设置）

        Returns:
            int: 配置项的值（整数）

        Raises:
            configparser.NoSectionError: 如果节不存在且 default 为 None
            configparser.NoOptionError: 如果选项不存在且 default 为 None
            ValueError: 如果值无法转换为整数
        """
        if default is not None:
            fallback = default
        try:
            if fallback is not None:
                return self.config.getint(section, option, fallback=fallback)
            else:
                return self.config.getint(section, option)
        except (configparser.NoSectionError, configparser.NoOptionError):
            if fallback is not None:
                return fallback
            raise

    def getfloat(
        self,
        section: str,
        option: str,
        default: Optional[float] = None,
        fallback: Optional[float] = None,
    ) -> float:
        """
        获取配置项（浮点数类型）

        Args:
            section: 配置节名称
            option: 配置项名称
            default: 默认值（如果配置项不存在）
            fallback: 备用默认值（如果 default 也未设置）

        Returns:
            float: 配置项的值（浮点数）

        Raises:
            configparser.NoSectionError: 如果节不存在且 default 为 None
            configparser.NoOptionError: 如果选项不存在且 default 为 None
            ValueError: 如果值无法转换为浮点数
        """
        if default is not None:
            fallback = default
        try:
            if fallback is not None:
                return self.config.getfloat(section, option, fallback=fallback)
            else:
                return self.config.getfloat(section, option)
        except (configparser.NoSectionError, configparser.NoOptionError):
            if fallback is not None:
                return fallback
            raise

    def getboolean(
        self,
        section: str,
        option: str,
        default: Optional[bool] = None,
        fallback: Optional[bool] = None,
    ) -> bool:
        """
        获取配置项（布尔类型）

        Args:
            section: 配置节名称
            option: 配置项名称
            default: 默认值（如果配置项不存在）
            fallback: 备用默认值（如果 default 也未设置）

        Returns:
            bool: 配置项的值（布尔值）
                支持的字符串值：true/false, yes/no, on/off, 1/0

        Raises:
            configparser.NoSectionError: 如果节不存在且 default 为 None
            configparser.NoOptionError: 如果选项不存在且 default 为 None
            ValueError: 如果值无法转换为布尔值
        """
        if default is not None:
            fallback = default
        try:
            if fallback is not None:
                return self.config.getboolean(section, option, fallback=fallback)
            else:
                return self.config.getboolean(section, option)
        except (configparser.NoSectionError, configparser.NoOptionError):
            if fallback is not None:
                return fallback
            raise

    def getlist(
        self,
        section: str,
        option: str,
        default: Optional[List[str]] = None,
        separator: str = ",",
    ) -> List[str]:
        """
        获取配置项（列表类型，从逗号分隔的字符串中解析）

        Args:
            section: 配置节名称
            option: 配置项名称
            default: 默认值（如果配置项不存在）
            separator: 分隔符，默认逗号

        Returns:
            List[str]: 配置项的值（列表）
        """
        try:
            value = self.get(section, option)
            if not value:
                return default if default is not None else []
            # 分割字符串并去除每个元素的空白
            return [item.strip() for item in value.split(separator) if item.strip()]
        except (configparser.NoSectionError, configparser.NoOptionError):
            if default is not None:
                return default
            return []

    def set(
        self,
        section: str,
        option: str,
        value: Union[str, int, float, bool],
    ) -> None:
        """
        设置配置项的值

        Args:
            section: 配置节名称（如果不存在会自动创建）
            option: 配置项名称
            value: 配置项的值（会自动转换为字符串）
        """
        # 如果节不存在，创建它
        if not self.config.has_section(section):
            self.config.add_section(section)

        # 将值转换为字符串
        if isinstance(value, bool):
            value_str = "true" if value else "false"
        else:
            value_str = str(value)

        self.config.set(section, option, value_str)

    def get_section(self, section: str) -> Dict[str, str]:
        """
        获取整个配置节的所有配置项

        Args:
            section: 配置节名称

        Returns:
            Dict[str, str]: 配置节的字典（键值对）
        """
        if not self.config.has_section(section):
            return {}

        return dict(self.config.items(section))

    def get_section_dict(
        self,
        section: str,
        type_hints: Optional[Dict[str, type]] = None,
    ) -> Dict[str, Any]:
        """
        获取整个配置节的所有配置项（带类型转换）

        Args:
            section: 配置节名称
            type_hints: 类型提示字典，例如 {"port": int, "enabled": bool}

        Returns:
            Dict[str, Any]: 配置节的字典（键值对，带类型转换）
        """
        if not self.config.has_section(section):
            return {}

        result = {}
        type_hints = type_hints or {}

        for option, value in self.config.items(section):
            # 根据类型提示进行转换
            if option in type_hints:
                target_type = type_hints[option]
                if target_type == int:
                    result[option] = self.config.getint(section, option)
                elif target_type == float:
                    result[option] = self.config.getfloat(section, option)
                elif target_type == bool:
                    result[option] = self.config.getboolean(section, option)
                elif target_type == list:
                    result[option] = self.getlist(section, option)
                else:
                    result[option] = value
            else:
                result[option] = value

        return result

    def has_section(self, section: str) -> bool:
        """
        检查配置节是否存在

        Args:
            section: 配置节名称

        Returns:
            bool: 是否存在该配置节
        """
        return self.config.has_section(section)

    def has_option(self, section: str, option: str) -> bool:
        """
        检查配置项是否存在

        Args:
            section: 配置节名称
            option: 配置项名称

        Returns:
            bool: 是否存在该配置项
        """
        return self.config.has_option(section, option)

    def remove_section(self, section: str) -> bool:
        """
        删除配置节

        Args:
            section: 配置节名称

        Returns:
            bool: 是否成功删除
        """
        return self.config.remove_section(section)

    def remove_option(self, section: str, option: str) -> bool:
        """
        删除配置项

        Args:
            section: 配置节名称
            option: 配置项名称

        Returns:
            bool: 是否成功删除
        """
        return self.config.remove_option(section, option)

    def save(self, config_path: Optional[Union[str, Path]] = None) -> bool:
        """
        保存配置文件

        Args:
            config_path: 保存路径（如果为 None，则使用初始化时的路径）

        Returns:
            bool: 是否成功保存
        """
        try:
            save_path = Path(config_path) if config_path else self.config_path
            # 确保目录存在
            save_path.parent.mkdir(parents=True, exist_ok=True)

            # 写入文件
            with open(save_path, "w", encoding=self.encoding) as f:
                self.config.write(f)
            return True
        except Exception:
            return False

    def sections(self) -> List[str]:
        """
        获取所有配置节的名称

        Returns:
            List[str]: 配置节名称列表
        """
        return self.config.sections()

    def options(self, section: str) -> List[str]:
        """
        获取指定配置节的所有配置项名称

        Args:
            section: 配置节名称

        Returns:
            List[str]: 配置项名称列表
        """
        if not self.config.has_section(section):
            return []
        return self.config.options(section)


# 便捷函数
def load_ini(config_path: Union[str, Path], encoding: str = "utf-8") -> IniConfig:
    """
    加载 INI 配置文件（便捷函数）

    Args:
        config_path: 配置文件路径
        encoding: 文件编码，默认 utf-8

    Returns:
        IniConfig: 配置文件对象

    Example:
        ```python
        from common.ini import load_ini

        config = load_ini('spiders/cde/config.ini')
        start_page = config.getint('scraper', 'start_page', default=1)
        redis_host = config.get('redis', 'host', default='localhost')
        ```
    """
    return IniConfig(config_path, encoding=encoding)


def create_ini(
    config_path: Union[str, Path],
    sections: Optional[Dict[str, Dict[str, Any]]] = None,
    encoding: str = "utf-8",
) -> IniConfig:
    """
    创建新的 INI 配置文件（便捷函数）

    Args:
        config_path: 配置文件路径
        sections: 配置节字典，格式：{"section_name": {"option": "value"}}
        encoding: 文件编码，默认 utf-8

    Returns:
        IniConfig: 配置文件对象

    Example:
        ```python
        from common.ini import create_ini

        config = create_ini('config.ini', {
            'scraper': {
                'start_page': 1,
                'end_page': 100,
                'thread_count': 5,
            },
            'redis': {
                'host': 'localhost',
                'port': 6379,
            }
        })
        config.save()
        ```
    """
    ini_config = IniConfig(config_path, encoding=encoding)

    if sections:
        for section_name, options in sections.items():
            for option, value in options.items():
                ini_config.set(section_name, option, value)

    return ini_config
