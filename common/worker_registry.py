"""Worker 注册工具模块。

提供统一的 Worker 动态导入和模块注册机制，供各业务模块的 workers/__init__.py 使用。
"""

from __future__ import annotations

import sys
from importlib import import_module


def _import_module_alias(
    name: str,
    dirs: dict[str, str],
    classes: dict[str, str],
    package: str,
    *,
    register_alias: bool = True,
) -> type:
    """导入模块并返回指定类，可选注册短名别名到 sys.modules。

    Args:
        name: 逻辑名称（如 "scraper"、"update"）。
        dirs: 名称到目录名的映射字典。
        classes: 名称到类名的映射字典。
        package: 当前包的完整名称。
        register_alias: 是否注册短名别名到 sys.modules。

    Returns:
        导入的类对象。

    Raises:
        KeyError: 名称在映射字典中不存在。
        ImportError: 模块导入失败。
        AttributeError: 模块中不存在指定的类名。
    """
    dir_name = dirs[name]
    class_name = classes[name]
    module = import_module(f".{dir_name}", package=package)
    if register_alias:
        sys.modules[f"{package}.{name}"] = module
        sys.modules.setdefault(f"{package}.{dir_name}", module)
    return getattr(module, class_name)


def register_worker(
    name: str,
    worker_dirs: dict[str, str],
    worker_classes: dict[str, str],
    package: str,
) -> type:
    """注册单个 Worker 类并设置模块别名。

    Args:
        name: Worker 的逻辑名称（如 "scraper"、"update"）。
        worker_dirs: 名称到目录名的映射字典。
        worker_classes: 名称到类名的映射字典。
        package: 当前 workers 包的完整名称。

    Returns:
        导入的 Worker 类对象。

    Examples:
        >>> cls = register_worker("scraper", _WORKER_DIRS, _WORKER_CLASSES, __name__)
    """
    return _import_module_alias(name, worker_dirs, worker_classes, package, register_alias=True)


def register_config(
    name: str,
    worker_dirs: dict[str, str],
    config_classes: dict[str, str],
    package: str,
) -> type:
    """注册单个 Config 类（不重复注册模块别名，由 register_worker 负责）。

    Args:
        name: Config 的逻辑名称（如 "scraper"、"update"）。
        worker_dirs: 名称到目录名的映射字典。
        config_classes: 名称到 Config 类名的映射字典。
        package: 当前 workers 包的完整名称。

    Returns:
        导入的 Config 类对象。

    Examples:
        >>> cls = register_config("scraper", _WORKER_DIRS, _CONFIG_CLASSES, __name__)
    """
    return _import_module_alias(name, worker_dirs, config_classes, package, register_alias=False)
