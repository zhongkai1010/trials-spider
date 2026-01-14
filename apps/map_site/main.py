"""
SOP 站点名称映射主程序

执行流程：
1. 读取配置文件并初始化日志系统
2. 初始化数据库连接
3. 从三个表中提取机构名称
4. 合并所有机构名称记录
5. 根据名称分类并批量插入到不同的表（eng_pure、cn_pure、traditional、cn_eng_mixed、none_lang）
6. 处理 map_site_name_cn_pure 表的 clean_name 字段（按分隔符分割）
"""

from pathlib import Path

from tqdm import tqdm

from common.log import setup_logger_from_config
from common.sqlite import DatabaseConfig, SQLiteClient

from run import run
from task import ProcessOptions
from utils.config import load_config, build_config
from utils.database import (
    extract_names_from_cfdi,
    extract_names_from_ctr,
    extract_names_from_cde,
)
from utils.handle import process_cn_pure_clean_name_by_separators
from utils.utils import merge_name_records
from utils.process import split_tasks

APP_NAME = "SOP 站点名称映射"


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
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务开始执行")
    logger.info("=" * 60)
    logger.info("步骤1: 配置文件读取，日志系统初始化，配置文件路径 = %s", config_path)

    # 步骤2: 解析配置
    config_dict = build_config(app_config, config_path)
    database_config = config_dict["database"]
    process_config = config_dict["process"]
    database_path = database_config["database_path"]
    use_wal_mode = database_config["use_wal_mode"]
    max_workers = process_config["max_workers"]

    logger.info("步骤2: 配置参数解析完成")
    logger.info("  - 数据库路径: %s", database_path)
    logger.info("  - WAL 模式: %s", use_wal_mode)
    logger.info("  - 最大进程数: %d", max_workers)

    # 步骤3: 初始化数据库连接
    if not database_path or str(database_path) == "":
        logger.error("步骤3失败: 数据库路径未配置")
        return

    try:
        database_path_str = str(database_path)
        db_config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=False,
        )
        db = SQLiteClient(database_path_str, db_config)
        logger.info("步骤3: 数据库连接初始化，数据库路径 = %s", database_path_str)
    except Exception as e:
        logger.error("步骤3失败: 数据库连接失败: %s", e, exc_info=True)
        return

    try:
        # 步骤4: 从三个表中提取机构名称
        logger.info("步骤4: 开始从三个表中提取机构名称...")

        cfdi_records = extract_names_from_cfdi(db)
        logger.info("步骤4: 从 cfdi_institutions 表提取，数量 = %d", len(cfdi_records))

        ctr_records = extract_names_from_ctr(db)
        logger.info(
            "步骤4: 从 ctr_trials_details 表的 applicant_institution 字段提取，数量 = %d",
            len(ctr_records),
        )

        cde_records = extract_names_from_cde(db)
        logger.info(
            "步骤4: 从 cde_trials 表的 principal_investigator_info 和 participating_institutions_info 字段提取，数量 = %d",
            len(cde_records),
        )

        # 步骤5: 合并所有机构名称记录
        logger.info("步骤5: 开始合并所有机构名称记录...")
        all_name_records = merge_name_records(cfdi_records, ctr_records, cde_records)
        logger.info(
            "步骤5: 合并后，总数量 = %d（CFDI: %d, CTR: %d, CDE: %d）",
            len(all_name_records),
            len(cfdi_records),
            len(ctr_records),
            len(cde_records),
        )

        if not all_name_records:
            logger.info("没有需要处理的记录，任务结束")
            return

        # 步骤6: 根据名称分类并批量插入到不同的表（使用多进程）
        logger.info("步骤6: 开始根据名称分类并批量插入到不同的表（多进程处理）...")
        total_count = len(all_name_records)

        # 准备处理选项
        process_options = ProcessOptions(
            database_path=str(database_path),
            use_wal_mode=use_wal_mode,
        )

        # 拆分任务
        task_ranges = split_tasks(total_count, max_workers)
        task_args = []
        for idx, (start, end) in enumerate(task_ranges):
            task_args.append((start, end, idx + 1, process_options))

        logger.info("步骤6: 任务拆分完成，共 %d 个任务", len(task_args))

        # 创建进度条
        with tqdm(
            total=total_count,
            desc="处理机构名称",
            unit="条",
            ncols=100,
            disable=False,
        ) as pbar:
            # 执行多进程处理
            results = run(logger, max_workers, all_name_records, task_args, pbar)

        # 汇总统计结果
        stats = {
            "eng_pure": 0,
            "cn_pure": 0,
            "traditional": 0,
            "cn_eng_mixed": 0,
            "none_lang": 0,
            "skipped": 0,
        }
        for result in results:
            for category in stats:
                stats[category] += result.get(category, 0)

        logger.info("步骤6: 分类处理完成，统计结果：")
        logger.info("  - map_site_name_eng_pure (纯英文): %d 条", stats["eng_pure"])
        logger.info("  - map_site_name_cn_pure (纯中文): %d 条", stats["cn_pure"])
        logger.info(
            "  - map_site_name_traditional (繁体中文): %d 条", stats["traditional"]
        )
        logger.info(
            "  - map_site_name_cn_eng_mixed (中英混合): %d 条", stats["cn_eng_mixed"]
        )
        logger.info("  - map_site_name_none_lang (无语言): %d 条", stats["none_lang"])
        logger.info("  - 跳过（已存在）: %d 条", stats["skipped"])
        total_inserted = (
            stats["eng_pure"]
            + stats["cn_pure"]
            + stats["traditional"]
            + stats["cn_eng_mixed"]
            + stats["none_lang"]
        )
        total_processed = total_inserted + stats["skipped"]
        logger.info(
            "步骤6: 总计处理 = %d 条（新增 = %d 条，跳过 = %d 条）",
            total_processed,
            total_inserted,
            stats["skipped"],
        )

        # 步骤7: 处理 map_site_name_cn_pure 表的 clean_name 字段
        logger.info("步骤7: 开始处理 map_site_name_cn_pure 表的 clean_name 字段...")

        # 查询记录数以创建进度条
        count_sql = """
            SELECT COUNT(*) as count
            FROM map_site_name_cn_pure
            WHERE clean_name IS NOT NULL
              AND clean_name != ''
        """
        count_rows = db.query(count_sql)
        total_count = count_rows[0]["count"] if count_rows else 0

        # 创建独立的进度条
        with tqdm(
            total=total_count,
            desc="处理 clean_name",
            unit="条",
            ncols=100,
            disable=False,
        ) as pbar:
            handle_stats = process_cn_pure_clean_name_by_separators(db, logger, pbar)

        logger.info(
            "步骤7: 处理完成，成功 = %d 条，更新 = %d 条，失败 = %d 条",
            handle_stats["success"],
            handle_stats["updated"],
            handle_stats["error"],
        )

    except Exception as e:
        logger.error("处理失败: %s", e, exc_info=True)
    finally:
        db.close()

    # 显示程序结束信息
    logger.info("=" * 60)
    logger.info(f"{APP_NAME} 任务结束执行")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
