"""INI 配置文件处理工具模块

提供 INI 配置文件的读取、写入、类型转换等功能。
支持读取、写入、验证配置文件，并提供便捷的类型转换方法。
"""

import configparser
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union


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


class ConfigManager:
    """统一配置管理器（通用实现）

    集中管理配置的加载、验证、访问等功能，解决配置管理分散的问题。
    支持配置验证、配置访问、配置热更新等功能。

    这是一个通用实现，通过传入配置构建函数和验证函数来实现特定项目的配置管理。
    """

    def __init__(
        self,
        config_path: Optional[Path] = None,
        build_config_func: Optional[Callable[[IniConfig, Path], Dict[str, Any]]] = None,
        validate_config_func: Optional[
            Callable[[Dict[str, Any]], Tuple[bool, str]]
        ] = None,
    ):
        """初始化配置管理器

        Args:
            config_path: 配置文件路径，如果为 None 则需要在使用前设置
            build_config_func: 配置构建函数，接受 (IniConfig, Path) 返回完整配置字典
            validate_config_func: 配置验证函数，接受配置字典返回 (是否有效, 错误信息)
        """
        self._config_path: Optional[Path] = (
            Path(config_path).resolve() if config_path else None
        )
        self._config: Optional[IniConfig] = None
        self._full_config: Optional[Dict[str, Any]] = None
        self._build_config_func = build_config_func
        self._validate_config_func = validate_config_func
        self._logger = logging.getLogger(__name__)

    def load(self) -> bool:
        """加载配置文件

        Returns:
            bool: 是否加载成功

        Raises:
            ValueError: 如果未设置 config_path 或 build_config_func
        """
        if self._config_path is None:
            raise ValueError("配置文件路径未设置，请在初始化时提供 config_path 参数")

        if self._build_config_func is None:
            raise ValueError(
                "配置构建函数未设置，请在初始化时提供 build_config_func 参数"
            )

        try:
            self._config = load_ini(self._config_path)
            self._full_config = self._build_config_func(self._config, self._config_path)
            self._logger.info(f"配置文件加载成功: {self._config_path}")
            return True
        except Exception as e:
            self._logger.error(f"配置文件加载失败: {e}")
            return False

    def validate(self) -> Tuple[bool, str]:
        """验证所有配置

        Returns:
            Tuple[bool, str]: (是否有效, 错误信息)
        """
        if self._full_config is None:
            return False, "配置未加载，请先调用 load() 方法"

        if self._validate_config_func is None:
            # 如果没有提供验证函数，默认返回成功
            return True, ""

        valid, error_msg = self._validate_config_func(self._full_config)
        return valid, error_msg

    def reload(self) -> bool:
        """重新加载配置文件（支持配置热更新）

        Returns:
            bool: 是否重新加载成功
        """
        self._logger.info("重新加载配置文件...")
        return self.load()

    def get_full_config(self) -> Dict[str, Any]:
        """获取完整配置字典

        Returns:
            Dict[str, Any]: 完整配置字典

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        return self._full_config

    def get_config_value(self, section: str, key: str, default: Any = None) -> Any:
        """获取配置值（支持嵌套访问，如 'scraper.start_page'）

        Args:
            section: 配置节名称（如 'scraper', 'download'）
            key: 配置键名（支持点号分隔的嵌套键，如 'timeout.page_load'）
            default: 默认值

        Returns:
            Any: 配置值，如果不存在则返回默认值

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")

        section_config = self._full_config.get(section, {})
        if not section_config:
            return default

        # 支持嵌套键访问（如 'timeout.page_load'）
        keys = key.split(".")
        value = section_config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default

        return value

    def is_enabled(self, section: str) -> bool:
        """检查某个模块是否启用

        Args:
            section: 配置节名称（如 'scraper', 'download', 'parser'）

        Returns:
            bool: 是否启用

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")

        section_config = self._full_config.get(section, {})
        return section_config.get("enabled", True)

    @property
    def config_path(self) -> Optional[Path]:
        """获取配置文件路径"""
        return self._config_path

    @config_path.setter
    def config_path(self, value: Path):
        """设置配置文件路径"""
        self._config_path = Path(value).resolve()

    @property
    def config(self) -> Optional[IniConfig]:
        """获取底层 IniConfig 对象"""
        return self._config
