"""执行 spiders 文件夹中的子文件夹的 run.py 文件

适用于 Windows 任务计划程序调用

用法:
    python scripts/run_spider.py [spider_name]

    如果不提供参数，将从配置文件读取默认的 spider 名称
    配置文件: scripts/spider_config.json
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


def get_project_root() -> Path:
    """获取项目根目录路径"""
    script_dir = Path(__file__).parent
    return script_dir.parent


def get_spiders_dir() -> Path:
    """获取 spiders 目录路径"""
    project_root = get_project_root()
    return project_root / "spiders"


def get_logs_dir() -> Path:
    """获取日志目录路径"""
    script_dir = Path(__file__).parent
    logs_dir = script_dir / "logs"
    logs_dir.mkdir(exist_ok=True)
    return logs_dir


class FileLogger:
    """文件日志记录器"""

    def __init__(self, file_path: Path):
        self.file_path = file_path
        self.file = None
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr

    def start(self):
        """开始记录日志"""
        try:
            self.file = open(self.file_path, "a", encoding="utf-8")
            # 写入分隔符和时间戳
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.file.write(f"\n{'=' * 80}\n")
            self.file.write(f"执行时间: {timestamp}\n")
            self.file.write(f"{'=' * 80}\n")
            self.file.flush()
        except Exception as e:
            print(f"[警告] 无法打开日志文件: {e}")

    def write(self, message: str):
        """写入日志"""
        if self.file:
            try:
                self.file.write(message)
                self.file.flush()
            except Exception:
                pass
        # 同时输出到控制台（如果任务计划程序需要）
        if self.original_stdout:
            try:
                self.original_stdout.write(message)
                self.original_stdout.flush()
            except Exception:
                pass

    def flush(self):
        """刷新缓冲区"""
        if self.file:
            self.file.flush()
        if self.original_stdout:
            self.original_stdout.flush()

    def stop(self):
        """停止记录日志"""
        if self.file:
            try:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self.file.write(f"\n{'=' * 80}\n")
                self.file.write(f"结束时间: {timestamp}\n")
                self.file.write(f"{'=' * 80}\n\n")
                self.file.close()
            except Exception:
                pass
            self.file = None


def get_config_file() -> Path:
    """获取配置文件路径"""
    script_dir = Path(__file__).parent
    return script_dir / "spider_config.json"


def load_config() -> dict:
    """加载配置文件"""
    config_file = get_config_file()
    default_config = {
        "default_spider": "ctr",
        "log_to_file": True,
        "log_filename": "spider_run.log",
    }

    if not config_file.exists():
        # 如果配置文件不存在，创建默认配置
        try:
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(default_config, f, ensure_ascii=False, indent=2)
            print(f"[信息] 已创建默认配置文件: {config_file}")
        except Exception as e:
            print(f"[警告] 无法创建配置文件: {e}，使用默认配置")

    try:
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as f:
                config = json.load(f)
                # 合并默认配置，确保所有字段都存在
                for key, value in default_config.items():
                    if key not in config:
                        config[key] = value
                return config
    except Exception as e:
        print(f"[警告] 读取配置文件失败: {e}，使用默认配置")

    return default_config


def list_available_spiders() -> list[str]:
    """列出所有可用的 spider 子文件夹"""
    spiders_dir = get_spiders_dir()
    if not spiders_dir.exists():
        return []

    available = []
    for item in spiders_dir.iterdir():
        if (
            item.is_dir()
            and not item.name.startswith("_")
            and not item.name.startswith(".")
        ):
            run_file = item / "run.py"
            if run_file.exists():
                available.append(item.name)
    return sorted(available)


def setup_logging(
    log_to_file: bool = True, log_filename: str = "spider_run.log"
) -> Optional[FileLogger]:
    """设置日志输出到文件"""
    if not log_to_file:
        return None

    logs_dir = get_logs_dir()
    log_file = logs_dir / log_filename

    logger = FileLogger(log_file)
    logger.start()
    return logger


def run_spider(spider_name: str, logger: Optional[FileLogger] = None) -> None:
    """
    执行指定 spider 的 run.py 文件

    Args:
        spider_name: spider 子文件夹名称（如 'ctr' 或 'cde'）
        logger: 日志记录器对象
    """
    spiders_dir = get_spiders_dir()

    if not spiders_dir.exists():
        error_msg = f"[错误] spiders 目录不存在: {spiders_dir}"
        print(error_msg)
        sys.exit(1)

    spider_path = spiders_dir / spider_name
    if not spider_path.exists():
        error_msg = f"[错误] spider 目录不存在: {spider_path}"
        print(error_msg)
        available = list_available_spiders()
        print(f"[提示] 可用的 spider: {', '.join(available)}")
        sys.exit(1)

    run_file = spider_path / "run.py"
    if not run_file.exists():
        error_msg = f"[错误] run.py 文件不存在: {run_file}"
        print(error_msg)
        sys.exit(1)

    # 将项目根目录添加到 sys.path，确保可以导入模块
    project_root = spiders_dir.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    # 动态导入并执行 run.py 的 main 函数
    try:
        # 构建模块路径
        module_name = f"spiders.{spider_name}.run"
        print(f"[信息] 正在执行: {module_name}")
        print(f"[信息] 文件路径: {run_file}")
        print(f"[信息] 执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 80)

        # 导入模块
        module = __import__(module_name, fromlist=["main"])
        if hasattr(module, "main"):
            # 执行 main 函数
            module.main()
            print("\n[完成] 脚本执行完成")
        else:
            error_msg = f"[错误] 模块 {module_name} 中没有找到 main() 函数"
            print(error_msg)
            sys.exit(1)

    except KeyboardInterrupt:
        print("\n[中断] 用户中断操作")
        sys.exit(130)  # 130 是标准的中断退出码
    except ImportError as e:
        error_msg = f"[错误] 导入模块失败: {e}"
        print(error_msg)
        print(f"[提示] 请确保模块路径正确: {module_name}")
        sys.exit(1)
    except Exception as e:
        error_msg = f"[错误] 执行过程中出现异常: {e}"
        print(error_msg)
        import traceback

        traceback.print_exc()
        sys.exit(1)
    finally:
        if logger:
            logger.stop()


def main():
    """主函数"""
    # 加载配置
    config = load_config()
    default_spider = config.get("default_spider", "ctr")
    log_to_file = config.get("log_to_file", True)
    log_filename = config.get("log_filename", "spider_run.log")

    # 设置日志记录
    logger = None
    if log_to_file:
        logger = setup_logging(log_to_file, log_filename)

    try:
        # 获取要执行的 spider 名称
        if len(sys.argv) >= 2:
            spider_name = sys.argv[1].strip()
        else:
            # 从配置文件读取默认值
            spider_name = default_spider
            print(f"[信息] 未指定 spider 名称，使用配置文件中的默认值: {spider_name}")

        # 验证 spider 名称
        available = list_available_spiders()
        if spider_name not in available:
            error_msg = f"[错误] 无效的 spider 名称: {spider_name}"
            print(error_msg)
            print(f"[提示] 可用的 spider: {', '.join(available)}")
            print(f"[提示] 配置文件路径: {get_config_file()}")
            sys.exit(1)

        # 执行 spider
        run_spider(spider_name, logger)

    except KeyboardInterrupt:
        print("\n[中断] 用户中断操作")
        if logger:
            logger.stop()
        sys.exit(130)
    except Exception as e:
        error_msg = f"[错误] 执行过程中出现异常: {e}"
        print(error_msg)
        import traceback

        traceback.print_exc()
        if logger:
            logger.stop()
        sys.exit(1)


if __name__ == "__main__":
    main()
