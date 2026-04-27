"""CFDI 数据归档 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 仅当 cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量为 0 时执行，否则跳过
3. 将下载目录复制到 save_dir/all
4. 将下载目录所有文件压缩为 save_dir/YYYYMMDD.zip
5. 重置所有记录的 is_update=0 和 is_parsed=0
6. 结果汇总和统计
"""

import logging
import shutil
import zipfile
from configparser import ConfigParser
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from common.worker import worker_run
from database.cfdi_institutions import (
    get_cfdi_institutions_not_updated_not_deleted_count,
    reset_all_institutions_is_update,
)
from utils.config import load_archive_config


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 数据归档主流程。仅当 is_update=1 且 is_deleted=0 的数量为 0 时执行。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        archive_config = load_archive_config(config, logger)
        download_dir = Path(archive_config.download_dir)
        save_dir = Path(archive_config.save_dir)

        if not archive_config.download_dir or not str(archive_config.download_dir).strip():
            logger.error("  [cfdi] 下载目录 download_dir 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        if not archive_config.save_dir or not str(archive_config.save_dir).strip():
            logger.error("  [cfdi] 保存目录 save_dir 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        logger.info("-" * 60)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤2: 检查 is_update=1 且 is_deleted=0 的数量，不为 0 则跳过

    logger.info("步骤2: 检查是否可执行（is_update=0 且 is_deleted=0 的数量须为 0）")

    try:
        with closing(SQLiteClient(archive_config.database_path, archive_config)) as db:
            updated_count = get_cfdi_institutions_not_updated_not_deleted_count(db)
        if updated_count != 0:
            logger.info(
                "  cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量为 %d，不为 0，跳过本 worker",
                updated_count,
            )
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 1, "error": 0}
    except Exception as e:
        logger.error("  查询数据库失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  条件满足，继续执行")
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 将下载目录复制到 save_dir/all

    logger.info("步骤3: 将下载目录复制到 save_dir/all")

    all_dir = save_dir / "all"
    files_copied = 0

    if download_dir.exists() and download_dir.is_dir():
        file_list = [f for f in download_dir.iterdir() if f.is_file()]
        all_dir.mkdir(parents=True, exist_ok=True)
        pbar = create_tqdm(
            total=len(file_list),
            desc="  复制到 save_dir/all",
            unit="个",
            ncols=120,
            leave=True,
            position=0,
        )
        try:
            for f in file_list:
                try:
                    dest = all_dir / f.name
                    shutil.copy2(str(f), str(dest))
                    files_copied += 1
                except Exception as e:
                    logger.error("  复制文件失败: %s, error=%s", f.name, e)
                pbar.update(1)
        finally:
            pbar.close()
        logger.info("  复制文件数: %d -> %s", files_copied, all_dir)
    else:
        logger.warning("  下载目录不存在或不是目录: %s", download_dir)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 将下载目录所有文件压缩为 save_dir/YYYYMMDD.zip，完成后清空下载目录

    logger.info("步骤4: 将下载目录所有文件压缩为 save_dir/YYYYMMDD.zip")

    date_str = datetime.now().strftime("%Y%m%d")
    zip_path = save_dir / f"{date_str}.zip"
    files_zipped = 0

    if download_dir.exists() and download_dir.is_dir():
        zip_file_list = [f for f in download_dir.iterdir() if f.is_file()]
        try:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                pbar = create_tqdm(
                    total=len(zip_file_list),
                    desc="  打包 zip",
                    unit="个",
                    ncols=120,
                    leave=True,
                    position=0,
                )
                try:
                    for f in zip_file_list:
                        zf.write(f, f.name)
                        files_zipped += 1
                        pbar.update(1)
                finally:
                    pbar.close()
            logger.info("  压缩文件数: %d -> %s", files_zipped, zip_path)

            for f in download_dir.iterdir():
                if f.is_file():
                    try:
                        f.unlink()
                    except Exception as e:
                        logger.error("  清空下载目录时删除失败: %s, error=%s", f.name, e)
            logger.info("  已清空下载目录: %s", download_dir)
        except Exception as e:
            logger.error("  压缩失败: %s", e)
    else:
        logger.warning("  下载目录不存在或不是目录: %s", download_dir)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 重置所有记录的 is_update=0 和 is_parsed=0

    logger.info("步骤5: 重置所有记录的 is_update=0 和 is_parsed=0")

    try:
        with closing(SQLiteClient(archive_config.database_path, archive_config)) as db:
            updated_count = reset_all_institutions_is_update(db)
        logger.info("  重置记录数: %d", updated_count)
    except Exception as e:
        logger.error("  重置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总和统计

    logger.info("步骤6: 结果汇总和统计")

    logger.info("  复制文件数: %d", files_copied)
    logger.info("  压缩文件数: %d", files_zipped)
    logger.info("  重置记录数: %d", updated_count)

    return {
        "ok": True,
        "total": files_copied + files_zipped,
        "inserted": files_copied,
        "skipped": 0,
        "error": 0,
    }

    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 数据归档 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
