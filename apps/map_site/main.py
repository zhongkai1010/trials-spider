"""
临床试验机构名称清理与映射

执行流程：
1. 读取配置文件并初始化日志系统
2. 初始化数据库连接
3. 从三个表中提取机构名称
4. 合并所有机构名称记录
5. 根据名称分类并批量插入到不同的表（eng_pure、cn_pure、traditional、cn_eng_mixed、none_lang）
6. 处理 map_site_name_cn_pure 表的 clean_name 字段（按分隔符分割）
"""

from pathlib import Path

from common.log import setup_logger_from_config
from utils.config import build_config, load_config
from workers.cde import worker_cde
from workers.cidf import worker_cidf
from workers.cn_name import worker_cn_name
from workers.ctr import worker_ctr

APP_NAME = "临床试验机构名称清理与映射"


def main():
    """主函数：程序入口，负责初始化和调用运行逻辑"""
    # 步骤1: 读取配置文件并初始化日志系统
    config_path = Path(__file__).parent / "config.ini"

    try:
        app_config = load_config(config_path)
    except FileNotFoundError as exc:
        print(f"警告: {exc}")
        return

    logger = setup_logger_from_config(app_config, APP_NAME)

    logger.info("步骤1: 配置文件读取，日志系统初始化，配置文件路径=%s", config_path)

    # 步骤2: 解析配置
    config_dict = build_config(app_config, config_path)
    database_config = config_dict["database"]
    process_config = config_dict["process"]
    database_path = database_config["database_path"]
    use_wal_mode = database_config["use_wal_mode"]
    max_workers = process_config["max_workers"]

    logger.info(
        "步骤2: 配置参数解析完成，数据库路径=%s，WAL模式=%s，最大线程数=%d",
        database_path,
        use_wal_mode,
        max_workers,
    )
    # 步骤3: 执行 CDE 写入
    cde_result = worker_cde(logger, database_path, use_wal_mode, max_workers)
    logger.info(
        "步骤3: CDE 写入 map_site_names 完成，ok=%s，total=%s，inserted=%s，skipped=%s，error=%s",
        cde_result.get("ok"),
        cde_result.get("total"),
        cde_result.get("inserted"),
        cde_result.get("skipped"),
        cde_result.get("error"),
    )

    # 步骤4: 执行 CFDI 写入
    cidf_result = worker_cidf(logger, database_path, use_wal_mode, max_workers)
    logger.info(
        "步骤4: CFDI 写入 map_site_names 完成，ok=%s，total=%s，inserted=%s，skipped=%s，error=%s",
        cidf_result.get("ok"),
        cidf_result.get("total"),
        cidf_result.get("inserted"),
        cidf_result.get("skipped"),
        cidf_result.get("error"),
    )

    # 步骤5: 执行 CTR 写入
    ctr_result = worker_ctr(logger, database_path, use_wal_mode, max_workers)
    logger.info(
        "步骤5: CTR 写入 map_site_names 完成，ok=%s，total=%s，inserted=%s，skipped=%s，error=%s",
        ctr_result.get("ok"),
        ctr_result.get("total"),
        ctr_result.get("inserted"),
        ctr_result.get("skipped"),
        ctr_result.get("error"),
    )

    cn_pure_result = worker_cn_name(logger, database_path, use_wal_mode, max_workers)
    logger.info(
        "步骤6: CN_PURE clean_name 后处理完成，ok=%s，total=%s，processed=%s，updated=%s，skipped=%s，error=%s",
        cn_pure_result.get("ok"),
        cn_pure_result.get("total"),
        cn_pure_result.get("processed"),
        cn_pure_result.get("updated"),
        cn_pure_result.get("skipped"),
        cn_pure_result.get("error"),
    )

    logger.info("步骤7: 全部 worker 执行完成")


if __name__ == "__main__":
    main()
