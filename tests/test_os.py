from pathlib import Path
import configparser


def main():
    config_path = Path(__file__).parent / "config.ini"
    print("当前文件路径: ", config_path)
    # 禁用插值功能，避免将 %(asctime)s 等日志格式字符串误认为配置项引用
    config = configparser.ConfigParser()
    config.read(config_path, encoding="utf-8")
    print(config.get("log", "enabled", fallback=False))
    print(config.get("log", "log_dir", fallback=""))
    print(config.get("log", "log_level", fallback="INFO"))
    print(config.get("log", "log_max_bytes", fallback=10000000))
    print(config.get("log", "log_backup_count", fallback=10))
    print(config.get("log", "log_encoding", fallback="utf-8"))
    print(config.get("log", "log_file_mode", fallback="w"))

if __name__ == "__main__":
    main()
