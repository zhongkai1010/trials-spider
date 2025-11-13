"""
配置文件读取示例
演示如何读取 app.ini 配置文件
"""

import os
import sys
import configparser
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def load_ini_config(config_path: str) -> configparser.ConfigParser:
    """
    读取 INI 格式的配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        configparser.ConfigParser: 配置解析器对象
    """
    print(f"\n{'=' * 60}")
    print(f"读取 INI 配置文件: {config_path}")
    print(f"{'=' * 60}")

    # 禁用插值功能，避免将 %(asctime)s 等日志格式字符串误认为配置项引用
    config = configparser.ConfigParser(interpolation=None)
    config.read(config_path, encoding="utf-8")

    return config


def display_ini_config(config: configparser.ConfigParser):
    """显示 INI 配置内容"""
    print("\n【Redis 配置】")
    if config.has_section("redis"):
        print(f"  Host: {config.get('redis', 'host')}")
        print(f"  Port: {config.getint('redis', 'port')}")
        print(f"  DB: {config.getint('redis', 'db')}")
        password = config.get("redis", "password")
        print(f"  Password: {'***' if password else '(空)'}")
        print(f"  Max Connections: {config.getint('redis', 'max_connections')}")

    print("\n【MySQL 配置】")
    if config.has_section("mysql"):
        print(f"  Host: {config.get('mysql', 'host')}")
        print(f"  Port: {config.getint('mysql', 'port')}")
        print(f"  Database: {config.get('mysql', 'database')}")
        print(f"  User: {config.get('mysql', 'user')}")
        password = config.get("mysql", "password")
        print(f"  Password: {'***' if password else '(空)'}")
        print(f"  Charset: {config.get('mysql', 'charset')}")
        print(f"  Pool Size: {config.getint('mysql', 'pool_size')}")

    print("\n【浏览器配置】")
    if config.has_section("browser"):
        print(f"  Headless: {config.getboolean('browser', 'headless')}")
        print(f"  Slow Mo: {config.getint('browser', 'slow_mo')}ms")
        print(
            f"  Viewport: {config.getint('browser', 'viewport_width')}x"
            f"{config.getint('browser', 'viewport_height')}"
        )
        user_agent = config.get("browser", "user_agent")
        print(f"  User Agent: {user_agent[:50]}...")
        print(f"  Locale: {config.get('browser', 'locale')}")
        print(f"  Timezone: {config.get('browser', 'timezone')}")
        browser_args = config.get("browser", "browser_args")
        print(f"  Browser Args: {len(browser_args.split(','))} 个")
        permissions = config.get("browser", "permissions")
        print(f"  Permissions: {permissions.split(',')}")


def get_redis_config_from_ini(config: configparser.ConfigParser) -> dict:
    """从 INI 配置中提取 Redis 配置"""
    redis_config = {}
    if config.has_section("redis"):
        redis_config["host"] = config.get("redis", "host")
        redis_config["port"] = config.getint("redis", "port")
        redis_config["db"] = config.getint("redis", "db")
        password = config.get("redis", "password")
        if password:
            redis_config["password"] = password
        redis_config["decode_responses"] = config.getboolean(
            "redis", "decode_responses"
        )
        redis_config["max_connections"] = config.getint("redis", "max_connections")
        redis_config["socket_timeout"] = config.getint("redis", "socket_timeout")
        redis_config["socket_connect_timeout"] = config.getint(
            "redis", "socket_connect_timeout"
        )
        redis_config["retry_on_timeout"] = config.getboolean(
            "redis", "retry_on_timeout"
        )
        redis_config["health_check_interval"] = config.getint(
            "redis", "health_check_interval"
        )
    return redis_config


def get_mysql_config_from_ini(config: configparser.ConfigParser) -> dict:
    """从 INI 配置中提取 MySQL 配置"""
    mysql_config = {}
    if config.has_section("mysql"):
        mysql_config["host"] = config.get("mysql", "host")
        mysql_config["port"] = config.getint("mysql", "port")
        mysql_config["database"] = config.get("mysql", "database")
        mysql_config["user"] = config.get("mysql", "user")
        mysql_config["password"] = config.get("mysql", "password")
        mysql_config["charset"] = config.get("mysql", "charset")
        mysql_config["collation"] = config.get("mysql", "collation")
        mysql_config["pool_size"] = config.getint("mysql", "pool_size")
        mysql_config["max_overflow"] = config.getint("mysql", "max_overflow")
        mysql_config["pool_timeout"] = config.getint("mysql", "pool_timeout")
        mysql_config["pool_recycle"] = config.getint("mysql", "pool_recycle")
        mysql_config["autocommit"] = config.getboolean("mysql", "autocommit")
        mysql_config["connect_timeout"] = config.getint("mysql", "connect_timeout")
    return mysql_config


def get_browser_config_from_ini(config: configparser.ConfigParser) -> dict:
    """从 INI 配置中提取浏览器配置（包括组装 headers）"""
    browser_config = {}
    if config.has_section("browser"):
        browser_config["headless"] = config.getboolean("browser", "headless")
        browser_config["slow_mo"] = config.getint("browser", "slow_mo")
        browser_config["viewport"] = {
            "width": config.getint("browser", "viewport_width"),
            "height": config.getint("browser", "viewport_height"),
        }
        browser_config["user_agent"] = config.get("browser", "user_agent")
        browser_config["locale"] = config.get("browser", "locale")
        browser_config["timezone"] = config.get("browser", "timezone")

        # 组装 headers 字典
        headers = {}
        for key in config.options("browser"):
            if key.startswith("header_"):
                header_name = key.replace("header_", "").replace("_", "-").title()
                headers[header_name] = config.get("browser", key)
        browser_config["headers"] = headers

        # 解析 browser_args（逗号分隔的字符串转为列表）
        browser_args_str = config.get("browser", "browser_args")
        browser_config["browser_args"] = [
            arg.strip() for arg in browser_args_str.split(",")
        ]

        # 解析 permissions（逗号分隔的字符串转为列表）
        permissions_str = config.get("browser", "permissions")
        browser_config["permissions"] = [p.strip() for p in permissions_str.split(",")]

        browser_config["javascript_enabled"] = config.getboolean(
            "browser", "javascript_enabled"
        )
        browser_config["accept_downloads"] = config.getboolean(
            "browser", "accept_downloads"
        )

    return browser_config


def main():
    """主函数：演示配置文件的读取和使用"""
    # 获取项目根目录
    project_root = Path(__file__).parent.parent
    ini_config_path = project_root / "configs" / "app.ini"

    print("\n" + "=" * 60)
    print("配置文件读取示例")
    print("=" * 60)

    # ============ 读取 INI 配置文件 ============
    if ini_config_path.exists():
        ini_config = load_ini_config(str(ini_config_path))
        display_ini_config(ini_config)

        print("\n【使用 INI 配置初始化】")
        redis_config = get_redis_config_from_ini(ini_config)
        mysql_config = get_mysql_config_from_ini(ini_config)
        browser_config = get_browser_config_from_ini(ini_config)

        print("  Redis 配置已提取:")
        print(f"    {redis_config}")
        print("  MySQL 配置已提取:")
        print(f"    Database: {mysql_config.get('database')}")
        print("  Browser 配置已提取:")
        print(f"    Headers 数量: {len(browser_config.get('headers', {}))}")
        print(f"    Browser Args 数量: {len(browser_config.get('browser_args', []))}")
        print(f"    Viewport: {browser_config.get('viewport')}")
    else:
        print(f"\n警告: INI 配置文件不存在: {ini_config_path}")

    print("\n" + "=" * 60)
    print("配置读取示例完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
