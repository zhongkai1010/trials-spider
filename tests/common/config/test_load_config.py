from common.config import load_config_file_to_dict
import os
from pathlib import Path


def print_dict(d, prefix=""):
    """递归打印字典，不换行"""
    for key, value in d.items():
        if isinstance(value, dict):
            # 如果是字典，递归打印，添加当前键作为前缀
            print_dict(value, prefix + f"{key}: ")
        elif isinstance(value, list):
            # 如果是列表，打印每个元素
            for item in value:
                print(f"{prefix}{key}:{item}")
        else:
            # 如果是其他类型，直接打印键值对
            print(f"{prefix}{key}:{value}")


def test_load_config_file_to_dict():
    # 获取脚本所在目录的绝对路径
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # 构建配置文件的绝对路径
    config_path = os.path.join(script_dir, "config.ini")
    
    result = load_config_file_to_dict(Path(config_path))
    print("配置文件解析结果:")
    print_dict(result)
    
    # 打印各个部分的配置
    print("\n===== 日志配置 =====")
    if "log" in result:
        print_dict(result["log"])
    
    print("\n===== 浏览器配置 =====")
    if "browser" in result:
        print_dict(result["browser"])
    
    print("\n===== 数据库配置 =====")
    if "database" in result:
        print_dict(result["database"])
    
    print("\n===== 解析器配置 =====")
    if "parser" in result:
        print_dict(result["parser"])


if __name__ == "__main__":
    test_load_config_file_to_dict()
