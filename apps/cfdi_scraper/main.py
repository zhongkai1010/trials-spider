"""
CFDI 临床试验机构备案数据采集主程序

执行流程：
1. 读取配置文件并初始化日志系统
2. 读取并打印完整配置信息
3. 初始化数据库和表结构
4. 发送请求获取数据并保存到数据库
5. 处理响应数据
"""

from pathlib import Path
from datetime import datetime

from common.log import setup_logger_from_config
from common.sqlite import DatabaseConfig, SQLiteClient
from utils.config import load_config
from utils.net import post_request
from utils.database import (
    batch_insert_or_update_cfdi_institutions,
    initialize_database_and_table,
)

APP_NAME = "药物和医疗器械临床试验机构备案系统数据采集"


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
    # 步骤1: 读取配置文件并初始化日志系统
    config_path = Path(__file__).parent / "config.ini"

    try:
        config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    logger = setup_logger_from_config(config, APP_NAME)
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)
    logger.info("步骤1: 配置文件读取，日志系统初始化，配置文件路径 = %s", config_path)

    # 步骤2: 读取并打印完整配置信息
    try:
        # 读取日志配置
        log_level = config.get("log", "level", fallback="INFO")
        log_dir = config.get("log", "log_dir", fallback="")
        log_filename = config.get("log", "log_filename", fallback="")
        logger.info(
            "步骤2: 日志配置读取，日志级别 = %s，日志目录 = %s，日志文件名 = %s",
            log_level,
            log_dir,
            log_filename,
        )

        # 读取数据库配置
        database_path = config.get("database", "database_path", fallback="")
        use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
        logger.info(
            "步骤2: 数据库配置读取，数据库路径 = %s，WAL 模式 = %s",
            database_path,
            use_wal_mode,
        )

        # 读取 API 配置
        base_url = config.get("api", "base_url", fallback="")
        retry_count = config.getint("api", "retry_count", fallback=3)
        timeout = config.getfloat("api", "timeout", fallback=30.0)
        request_delay = config.getfloat("api", "request_delay", fallback=1.0)
        user_agent = config.get("api", "user_agent", fallback="")
        referer = config.get("api", "referer", fallback="")
        logger.info(
            "步骤2: API 配置读取，基础 URL = %s，重试次数 = %d，超时时间 = %.1f 秒，请求间隔 = %.1f 秒",
            base_url,
            retry_count,
            timeout,
            request_delay,
        )
        logger.info(
            "步骤2: API 配置读取，User-Agent = %s",
            user_agent[:50] + "..." if len(user_agent) > 50 else user_agent,
        )
        logger.info("步骤2: API 配置读取，Referer = %s", referer)

        # 读取医疗器械节点配置
        medical_start_page = config.getint("medical_device", "start_page", fallback=1)
        medical_page_size = config.getint("medical_device", "page_size", fallback=100)
        logger.info(
            "步骤2: 医疗器械节点配置读取，起始页数 = %d，每页数量 = %d",
            medical_start_page,
            medical_page_size,
        )

        # 读取药物节点配置
        drug_start_page = config.getint("drug", "start_page", fallback=1)
        drug_page_size = config.getint("drug", "page_size", fallback=100)
        logger.info(
            "步骤2: 药物节点配置读取，起始页数 = %d，每页数量 = %d",
            drug_start_page,
            drug_page_size,
        )

    except Exception as e:
        logger.error("步骤2失败: 配置读取失败: %s", e, exc_info=True)
        return

    # 步骤3: 初始化数据库和表结构
    try:
        database_path_obj = Path(database_path)
        database_path_str = initialize_database_and_table(
            logger,
            database_path_obj,
            create_if_not_exists=True,
            use_wal_mode=use_wal_mode,
        )
        logger.info("步骤3: 数据库和表结构初始化，数据库路径 = %s", database_path_str)
    except Exception as e:
        logger.error("步骤3失败: 数据库初始化失败: %s", e, exc_info=True)
        return

    # 步骤4: 处理药物数据采集
    try:
        logger.info(
            "步骤4: 开始药物数据采集，起始页 = %d，每页数量 = %d",
            drug_start_page,
            drug_page_size,
        )

        # 创建数据库连接
        config_db = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=True)
        db = SQLiteClient(database_path, config_db)

        try:
            # 先请求第一页获取总记录数
            first_result = post_request(
                config,
                logger,
                data={
                    "recordNo": "",
                    "compName": "",
                    "attributionArea": "",
                    "profId": "",
                    "prof": "",
                    "profperson": "",
                    "pageSize": drug_page_size,
                    "curPage": drug_start_page,
                    "sortName": "",
                    "sortOrder": "",
                },
                params={
                    "method": "handle06",
                    "_dt": datetime.now().strftime("%Y%m%d%H%M%S"),
                },
            )

            if not isinstance(first_result, dict) or not first_result.get("success"):
                logger.error("步骤4失败: 药物数据请求返回格式错误")
                return

            # 处理返回的数据
            data_list = first_result.get("data", [])
            insert_count = 0
            update_count = 0
            if data_list:
                insert_count, update_count = batch_insert_or_update_cfdi_institutions(
                    db, data_list
                )
                logger.info(
                    "步骤4: 药物数据采集完成，起始页 = %d，每页数量 = %d，插入 = %d，更新 = %d",
                    drug_start_page,
                    drug_page_size,
                    insert_count,
                    update_count,
                )
            else:
                logger.info(
                    "步骤4: 药物数据采集完成，起始页 = %d，每页数量 = %d，无数据",
                    drug_start_page,
                    drug_page_size,
                )

        finally:
            db.close()

    except Exception as e:
        logger.error("步骤4失败: 药物数据采集失败: %s", e, exc_info=True)
        return

    # 步骤5: 处理医疗器械数据采集
    try:
        logger.info(
            "步骤5: 开始医疗器械数据采集，起始页 = %d，每页数量 = %d",
            medical_start_page,
            medical_page_size,
        )

        # 创建数据库连接
        config_db = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=True)
        db = SQLiteClient(database_path, config_db)

        try:
            # 先请求第一页获取总记录数
            first_result = post_request(
                config,
                logger,
                data={
                    "recordNo": "",
                    "compName": "",
                    "attributionArea": "",
                    "profId": "",
                    "prof": "",
                    "profperson": "",
                    "pageSize": medical_page_size,
                    "curPage": medical_start_page,
                    "sortName": "",
                    "sortOrder": "",
                },
                params={
                    "method": "handle05",
                    "_dt": datetime.now().strftime("%Y%m%d%H%M%S"),
                },
            )

            if not isinstance(first_result, dict) or not first_result.get("success"):
                logger.error("步骤5失败: 医疗器械数据请求返回格式错误")
                return

            # 处理返回的数据
            data_list = first_result.get("data", [])
            insert_count = 0
            update_count = 0
            if data_list:
                insert_count, update_count = batch_insert_or_update_cfdi_institutions(
                    db, data_list
                )
                logger.info(
                    "步骤5: 医疗器械数据采集完成，起始页 = %d，每页数量 = %d，插入 = %d，更新 = %d",
                    medical_start_page,
                    medical_page_size,
                    insert_count,
                    update_count,
                )
            else:
                logger.info(
                    "步骤5: 医疗器械数据采集完成，起始页 = %d，每页数量 = %d，无数据",
                    medical_start_page,
                    medical_page_size,
                )

        finally:
            db.close()

    except Exception as e:
        logger.error("步骤5失败: 医疗器械数据采集失败: %s", e, exc_info=True)
        return

    # 显示程序结束信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
