"""CDE 数据归档 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 重置解析状态
3. 检查更新状态
4. 将下载目录下所有 HTML 复制到 save_dir/all，文件名规范为注册号（如 CTR20130017.html）
5. 确定归档日期并确保 save_dir 存在
6. 将下载目录下所有文件打包为 zip（如 20260131.zip）放到 save_dir，打包后清空下载目录
7. 结果汇总和统计

该模块负责协调整个数据归档流程，包括配置加载、文件迁移和状态重置。
"""

import logging
import shutil
import zipfile
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from apps.cde_trial.constants import LAST_UPDATED_COUNT_KEY
from common.database import SQLiteClient
from common.file import read_status_value
from common.tqdm import create_tqdm
from common.worker import worker_run
from utils.config import load_archive_config
from utils.file import stem_to_reg_no


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 数据归档主流程

    执行流程：
    1. 加载配置和初始化
    2. 重置解析状态
    3. 检查更新状态
    4. 将下载目录下所有 HTML 复制到 save_dir/all，文件名规范为注册号（如 CTR20130017.html）
    5. 确定归档日期并确保 save_dir 存在
    6. 将下载目录下所有文件打包为 zip 放到 save_dir，打包后清空下载目录
    7. 结果汇总和统计

    Args:
        section: 配置节点名称
        config: 配置对象
        logger: 日志对象

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        archive_config = load_archive_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤2: 重置解析状态

    logger.info("步骤2: 重置解析状态")

    db = SQLiteClient(archive_config.database_path, archive_config)
    reset_count = 0

    try:
        # 将所有记录的 is_parsed 设置为 0
        db.execute_and_commit("UPDATE cde_trials SET is_parsed = 0")
        reset_count = db.execute("SELECT changes()").fetchone()[0]
        logger.info("  重置解析状态完成，重置记录数=%d", reset_count)
    except Exception as e:
        logger.error("  重置解析状态失败: %s", e, exc_info=True)
        db.close()
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        db.close()

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 检查更新状态

    logger.info("步骤3: 检查更新状态")

    update_status_file = Path(archive_config.download_dir) / archive_config.status_file

    last_updated_count = read_status_value(
        update_status_file,
        LAST_UPDATED_COUNT_KEY,
        logger,
        "最后更新的记录个数",
    )

    if last_updated_count is None or last_updated_count != 0:
        if last_updated_count is None:
            logger.info("  更新状态文件不存在或为空，跳过归档")
        else:
            logger.info("  最后更新的个数 = %d（不等于 0），跳过归档", last_updated_count)
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 1,
            "error": 0,
        }

    logger.info("  最后更新的个数 = 0，所有文件已处理，开始执行归档")
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 将下载目录下所有 HTML 复制到 save_dir/all（文件名规范为注册号）

    logger.info("步骤4: 将下载目录下所有 HTML 复制到 save_dir/all，文件名规范为注册号")

    save_dir_path = Path(archive_config.save_dir)
    all_dir = save_dir_path / "all"
    download_path = Path(archive_config.download_dir)
    copy_count = 0
    copy_error_count = 0

    try:
        all_dir.mkdir(parents=True, exist_ok=True)
        html_files = [p for p in download_path.iterdir() if p.is_file() and p.suffix.lower() == ".html"]
        pbar = create_tqdm(total=len(html_files), desc="步骤4 复制HTML到all", unit="个", leave=True, position=0)
        try:
            for file_path in html_files:
                reg_no = stem_to_reg_no(file_path.stem)
                dest_name = f"{reg_no}.html"
                dest_file = all_dir / dest_name
                try:
                    shutil.copy2(file_path, dest_file)
                    copy_count += 1
                    logger.debug("  已复制: %s -> %s", file_path.name, dest_name)
                except OSError as e:
                    copy_error_count += 1
                    logger.error("  复制失败: %s -> %s, 错误: %s", file_path.name, dest_name, e, exc_info=True)
                finally:
                    pbar.update(1)
        finally:
            pbar.close()
        logger.info("  复制完成: %s，成功=%d，失败=%d", all_dir, copy_count, copy_error_count)
    except OSError as e:
        logger.error("  创建 all 目录或复制失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 确定归档日期并确保 save_dir 存在

    logger.info("步骤5: 确定归档日期并确保 save_dir 存在")

    date_str = datetime.now().strftime("%Y%m%d")

    try:
        save_dir_path.mkdir(parents=True, exist_ok=True)
        logger.info("  归档日期: %s，归档目录: %s", date_str, save_dir_path)
    except OSError as e:
        logger.error("  创建归档目录失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 将下载目录下所有文件打包为 zip 放到 save_dir

    logger.info("步骤6: 将下载目录下所有文件打包为 zip 放到 save_dir")

    zip_name = f"{date_str}.zip"
    zip_path = save_dir_path / zip_name
    archived_count = 0
    error_count = 0

    try:
        file_list = [p for p in download_path.iterdir() if p.is_file()]
        if not file_list:
            logger.info("  下载目录下无文件，跳过打包")
        else:
            success_paths: list = []
            pbar = create_tqdm(total=len(file_list), desc="步骤6 打包zip", unit="个", leave=True, position=0)
            try:
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for file_path in file_list:
                        try:
                            zf.write(file_path, arcname=file_path.name)
                            archived_count += 1
                            success_paths.append(file_path)
                            logger.debug("  已打包: %s", file_path.name)
                        except OSError as e:
                            error_count += 1
                            logger.error("  打包失败: %s, 错误: %s", file_path.name, e, exc_info=True)
                        finally:
                            pbar.update(1)
            finally:
                pbar.close()
            logger.info("  打包完成: %s，成功=%d，失败=%d", zip_path, archived_count, error_count)
            for file_path in success_paths:
                try:
                    file_path.unlink()
                except OSError as e:
                    logger.warning("  删除已打包文件失败: %s, %s", file_path.name, e)
            if success_paths:
                logger.info("  已删除下载目录中已打包的 %d 个文件", len(success_paths))
    except OSError as e:
        logger.error("  创建或写入 zip 失败: %s", e, exc_info=True)
        error_count += 1

    logger.info("-" * 60)

    # endregion

    # region 步骤7: 结果汇总和统计

    logger.info("步骤7: 结果汇总和统计")

    logger.info("  复制到 all 目录: %d，失败: %d", copy_count, copy_error_count)
    logger.info("  归档文件数: %d", archived_count)
    logger.info("  重置记录数: %d", reset_count)
    logger.info("  归档失败数: %d", error_count)

    # endregion

    return {
        "ok": error_count == 0,
        "total": archived_count,
        "inserted": archived_count,
        "skipped": 0,
        "error": error_count,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
