"""
测试 logging 对 tqdm 进度条显示的影响

此测试用于验证：
1. 控制台 logging 输出会干扰 tqdm 进度条的显示
2. 移除控制台 logging 后，tqdm 进度条可以正常显示
3. 文件 logging 不会影响 tqdm 进度条的显示
"""

import configparser
import logging
import time

from pathlib import Path
from tqdm import tqdm
from common.log import (
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)


def test_tqdm_with_console_logging():
    """测试场景1：有控制台 logging 时，tqdm 进度条会被干扰"""
    print("\n" + "=" * 60)
    print("测试场景1：有控制台 logging 时 tqdm 的显示效果")
    print("=" * 60)

    # 创建 logger 并添加控制台处理器
    logger = logging.getLogger("test_with_console")
    logger.setLevel(logging.INFO)

    # 清除可能存在的处理器
    logger.handlers.clear()

    # 添加控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 创建进度条
    pbar = tqdm(total=10, desc="场景1: 有控制台日志", unit="项", ncols=100)

    # 模拟处理过程，同时输出日志
    for i in range(10):
        time.sleep(0.2)  # 模拟处理时间
        logger.info(f"处理第 {i + 1} 项数据")
        pbar.update(1)

    pbar.close()
    print("\n观察：控制台日志输出会打断进度条，导致进度条显示混乱\n")


def test_tqdm_without_console_logging():
    """测试场景2：移除控制台 logging 后，tqdm 进度条正常显示"""
    print("\n" + "=" * 60)
    print("测试场景2：移除控制台 logging 后 tqdm 的显示效果")
    print("=" * 60)

    # 创建 logger 并添加控制台处理器
    logger = logging.getLogger("test_without_console")
    logger.setLevel(logging.INFO)

    # 清除可能存在的处理器
    logger.handlers.clear()

    # 添加控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 添加文件处理器（文件日志不影响进度条）
    log_file = Path(__file__).parent / "test_tqdm.log"
    file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 移除控制台处理器，保留文件处理器
    remove_console_handlers(logger)

    # 创建进度条
    pbar = tqdm(total=10, desc="场景2: 无控制台日志", unit="项", ncols=100)

    # 模拟处理过程，日志只输出到文件
    for i in range(10):
        time.sleep(0.2)  # 模拟处理时间
        logger.info(f"处理第 {i + 1} 项数据（仅写入文件）")
        pbar.update(1)

    pbar.close()
    print(f"\n观察：进度条显示正常，日志已写入文件: {log_file}\n")


def test_tqdm_with_restored_logging():
    """测试场景3：先移除控制台 logging，处理完成后恢复"""
    print("\n" + "=" * 60)
    print("测试场景3：动态移除和恢复控制台 logging")
    print("=" * 60)

    # 创建配置文件对象
    config = configparser.ConfigParser()
    config.add_section("log")
    config.set("log", "level", "INFO")
    config.set("log", "console", "True")
    config.set("log", "file", "True")
    config.set("log", "encoding", "utf-8")

    # 设置日志文件路径
    log_file = Path(__file__).parent / "test_tqdm_restored.log"
    config.set("log", "log_dir", str(log_file.parent))
    config.set("log", "log_filename", log_file.name)

    # 使用 setup_logger_from_config 初始化 logger
    logger = setup_logger_from_config(config, "test_restored")
    logger.info("开始处理任务")

    # 移除控制台处理器
    remove_console_handlers(logger)
    logger.info("控制台日志已移除（此日志只写入文件）")

    # 创建进度条
    pbar = tqdm(total=10, desc="场景3: 动态控制日志", unit="项", ncols=100)

    # 模拟处理过程
    for i in range(10):
        time.sleep(0.2)  # 模拟处理时间
        logger.info(f"处理第 {i + 1} 项数据（仅写入文件）")
        pbar.update(1)

    pbar.close()

    # 使用 restore_handlers_from_config 恢复控制台日志处理器
    restore_handlers_from_config(logger, config, clear_all=False)

    logger.info("任务完成，控制台日志已恢复")
    print(f"\n观察：处理过程中进度条正常，完成后日志恢复，日志文件: {log_file}\n")


def test_tqdm_with_frequent_logging():
    """测试场景4：频繁的 logging 输出对 tqdm 的影响"""
    print("\n" + "=" * 60)
    print("测试场景4：频繁 logging 输出对 tqdm 的影响")
    print("=" * 60)

    # 创建 logger 并添加控制台处理器
    logger = logging.getLogger("test_frequent")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    print("\n子场景4.1：有控制台日志 + 频繁输出")
    pbar1 = tqdm(total=20, desc="子场景4.1", unit="项", ncols=100)
    for i in range(20):
        time.sleep(0.1)
        logger.info(f"频繁日志输出 {i + 1}")
        pbar1.update(1)
    pbar1.close()
    print("观察：进度条被频繁打断，显示混乱\n")

    # 移除控制台处理器
    remove_console_handlers(logger)

    print("子场景4.2：无控制台日志 + 频繁输出（仅文件）")
    pbar2 = tqdm(total=20, desc="子场景4.2", unit="项", ncols=100)
    for i in range(20):
        time.sleep(0.1)
        logger.info(f"频繁日志输出 {i + 1}（仅文件）")
        pbar2.update(1)
    pbar2.close()
    print("观察：进度条显示正常，不受文件日志影响\n")


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("tqdm 与 logging 交互测试")
    print("=" * 60)
    print("\n此测试将展示 logging 输出对 tqdm 进度条显示的影响")
    print("请观察不同场景下进度条的显示效果\n")

    # 运行所有测试场景
    test_tqdm_with_console_logging()
    time.sleep(1)

    test_tqdm_without_console_logging()
    time.sleep(1)

    test_tqdm_with_restored_logging()
    time.sleep(1)

    test_tqdm_with_frequent_logging()

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
    print("\n结论：")
    print("1. 控制台 logging 输出会干扰 tqdm 进度条的显示")
    print("2. 使用 remove_console_handlers() 移除控制台日志后，进度条可以正常显示")
    print("3. 文件 logging 不会影响 tqdm 进度条的显示")
    print("4. 处理完成后可以使用 restore_handlers_from_config() 恢复控制台日志")
    print("\n")
