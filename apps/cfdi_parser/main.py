"""
CFDI 临床试验机构备案数据解析主程序

执行流程：
1. 读取配置文件并初始化日志系统
2. 读取并打印完整配置信息
3. 验证必需路径
4. 调用解析模块处理所有文件
"""

import os
from pathlib import Path

from common.log import (
    remove_console_handlers,
    restore_handlers_from_config,
    setup_logger_from_config,
)

from utils.config import ParserConfig, build_config, load_config
from workers.address import worker_address
from workers.geocoder import worker_geocoder
from workers.province import worker_province
from workers.parser import worker_parser

APP_NAME = "CFDI临床试验机构备案数据解析"


def main():
    """
    主函数：程序入口，负责初始化和调用运行逻辑。

    执行步骤：
    1. 读取配置文件
    2. 初始化日志对象
    3. 读取解析配置
    4. 验证必需路径
    5. 从 HTML 文件目录读取待处理文件
    6. 顺序处理所有文件
    """
    # 步骤1: 读取配置文件
    config_path = Path(__file__).parent / "config.ini"
    try:
        app_config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    # 步骤2: 初始化日志对象
    logger = setup_logger_from_config(app_config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)
    logger.info("步骤1: 配置文件读取完成，路径 = %s", config_path)

    # 步骤3: 解析配置
    parser_config: ParserConfig = build_config(app_config, config_path)
    logger.info("步骤2: 配置参数解析完成")
    logger.info("  - HTML 文件目录: %s", parser_config.html_dir)
    logger.info("  - 数据库路径: %s", parser_config.database_path)
    logger.info("  - 公共库文件目录: %s", parser_config.save_dir)
    logger.info("  - 删除文件: %s", parser_config.delete_file)
    logger.info("  - WAL 模式: %s", parser_config.use_wal_mode)

    # 步骤4: 验证必需路径
    if not parser_config.html_dir or str(parser_config.html_dir) == "":
        logger.error("步骤3失败: HTML 文件目录不能为空")
        return
    if not parser_config.html_dir.exists():
        logger.error("步骤3失败: HTML 文件目录不存在 - %s", parser_config.html_dir)
        return
    logger.info("步骤3: 必需路径验证通过")

    # 步骤5: 调用解析模块处理所有文件
    logger.info("步骤4: 开始调用解析模块处理所有文件...")
    remove_console_handlers(logger)

    try:
        save_dir = parser_config.save_dir if parser_config.save_dir else None
        success_count, error_count = worker_parser(
            html_dir=parser_config.html_dir,
            database_path=str(parser_config.database_path),
            save_dir=save_dir,
            delete_file_flag=parser_config.delete_file,
            use_wal_mode=parser_config.use_wal_mode,
            logger=logger,
        )
    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        restore_handlers_from_config(logger, app_config, clear_all=False)

    # 步骤6: 汇总解析统计结果
    logger.info(
        "步骤5: 解析统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        success_count + error_count,
        success_count,
        error_count,
    )
    logger.info("-" * 60)

    # 步骤7: 调用地址解析模块处理所有记录的地址字段
    logger.info("步骤6: 开始调用地址解析模块处理所有记录的地址字段...")
    remove_console_handlers(logger)

    try:
        address_success_count, address_error_count = worker_address(
            database_path=str(parser_config.database_path),
            use_wal_mode=parser_config.use_wal_mode,
            logger=logger,
        )
    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        restore_handlers_from_config(logger, app_config, clear_all=False)

    # 步骤8: 汇总地址解析统计结果
    logger.info(
        "步骤7: 地址解析统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        address_success_count + address_error_count,
        address_success_count,
        address_error_count,
    )
    logger.info("-" * 60)

    # 步骤9: 调用地址补全模块处理 province 为空字符串的记录
    logger.info("步骤8: 开始调用地址补全模块处理 province 为空字符串的记录...")
    remove_console_handlers(logger)

    try:
        complete_success_count, complete_error_count = worker_province(
            database_path=str(parser_config.database_path),
            use_wal_mode=parser_config.use_wal_mode,
            logger=logger,
        )
    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        restore_handlers_from_config(logger, app_config, clear_all=False)

    # 步骤10: 汇总地址补全统计结果
    logger.info(
        "步骤9: 地址补全统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        complete_success_count + complete_error_count,
        complete_success_count,
        complete_error_count,
    )
    logger.info("-" * 60)

    # 步骤11: 调用地理编码模块处理 city 或 district 为空字符串的记录
    logger.info("步骤10: 开始调用地理编码模块处理 city 或 district 为空字符串的记录...")
    remove_console_handlers(logger)

    try:
        geocoder_success_count, geocoder_error_count = worker_geocoder(
            database_path=str(parser_config.database_path),
            use_wal_mode=parser_config.use_wal_mode,
            logger=logger,
        )
    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        restore_handlers_from_config(logger, app_config, clear_all=False)

    # 步骤12: 汇总地理编码统计结果
    logger.info(
        "步骤11: 地理编码统计结果汇总，总处理 = %d，成功 = %d，失败 = %d",
        geocoder_success_count + geocoder_error_count,
        geocoder_success_count,
        geocoder_error_count,
    )
    logger.info("-" * 60)

    # 显示程序结束信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
        os._exit(1)
