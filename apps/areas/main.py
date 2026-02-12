"""
地区数据导入主程序

执行流程：
1. 读取配置文件并初始化日志系统
2. 初始化数据库连接
3. 读取 all.json 文件
4. 解析并导入地区数据到 trials_areas 表
"""

from pathlib import Path

from common.database import DatabaseConfig, SQLiteClient
from common.log import load_log_config, setup_logger_from_config
from utils.config import build_config, load_config
from utils.database import ensure_trials_areas_table, load_areas_from_json, parse_and_insert_areas

APP_NAME = "地区数据导入"


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
    # 步骤1: 读取配置文件并初始化日志系统
    config_path = Path(__file__).parent / "config.ini"

    try:
        app_config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    log_config = load_log_config(app_config, name="地区数据导入", log_filename="areas.log")
    logger = setup_logger_from_config(log_config)
    logger.info("-" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("-" * 60)
    logger.info("步骤1: 配置文件读取，日志系统初始化，配置文件路径 = %s", config_path)

    # 步骤2: 解析配置
    config_dict = build_config(app_config, config_path)
    database_config = config_dict["database"]
    database_path = database_config["database_path"]
    use_wal_mode = database_config["use_wal_mode"]
    create_if_not_exists = database_config.get("create_if_not_exists", True)

    logger.info("步骤2: 配置参数解析完成")
    logger.info("  - 数据库路径: %s", database_path)
    logger.info("  - WAL 模式: %s", use_wal_mode)
    logger.info("  - 数据库不存在自动创建: %s", create_if_not_exists)

    # 步骤3: 初始化数据库连接
    if not database_path or str(database_path) == "":
        logger.error("步骤3失败: 数据库路径未配置")
        return

    try:
        database_path_str = str(database_path)
        db_config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=bool(create_if_not_exists),
        )
        db = SQLiteClient(database_path_str, db_config)
        logger.info("步骤3: 数据库连接初始化，数据库路径 = %s", database_path_str)
    except Exception as e:
        logger.error("步骤3失败: 数据库连接失败: %s", e, exc_info=True)
        return

    # 确保目标表存在
    try:
        ensure_trials_areas_table(db)
    except Exception as e:
        logger.error("步骤3失败: trials_areas 建表失败: %s", e, exc_info=True)
        return

    # 步骤4: 读取 JSON 文件
    json_path = Path(__file__).parent / "all.json"
    if not json_path.exists():
        logger.error("步骤4失败: JSON 文件不存在: %s", json_path)
        return

    try:
        logger.info("步骤4: 开始读取 JSON 文件，文件路径 = %s", json_path)
        areas_data = load_areas_from_json(json_path)
        logger.info("步骤4: JSON 文件读取完成，数据条数 = %d", len(areas_data))
    except Exception as e:
        logger.error("步骤4失败: JSON 文件读取失败: %s", e, exc_info=True)
        return

    # 步骤5: 解析并导入数据
    try:
        logger.info("步骤5: 开始解析并导入地区数据...")
        stats = parse_and_insert_areas(db, areas_data, default_country="中国")
        logger.info(
            "步骤5: 数据导入完成，成功 = %d 条，跳过 = %d 条，失败 = %d 条",
            stats["success"],
            stats["skipped"],
            stats["error"],
        )
    except Exception as e:
        logger.error("步骤5失败: 数据导入失败: %s", e, exc_info=True)
        return

    logger.info("-" * 60)
    logger.info(f"{APP_NAME} 任务执行完成")
    logger.info("-" * 60)


if __name__ == "__main__":
    main()
