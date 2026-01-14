"""
CFDI 数据解析工作模块

负责读取 HTML 文件、解析数据、更新数据库的核心逻辑。
"""

import logging
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Optional, Tuple

from tqdm import tqdm

from common.file import delete_file, get_file_content
from common.sqlite import DatabaseConfig, SQLiteClient

from utils.address import parse_address
from utils.database import (
    get_institution_address_info,
    update_cfdi_institution_data,
)
from utils.html import parse_from_html


def process_single_institution(
    registration_number: str,
    html_dir: Path,
    save_dir: Optional[Path],
    delete_file_flag: bool,
    db: SQLiteClient,
    logger: logging.Logger,
) -> Tuple[bool, bool]:
    """处理单个机构数据

    读取 HTML 文件、解析内容、更新数据库、复制文件到公共库。

    Args:
        registration_number: 备案号
        html_dir: HTML 文件目录
        save_dir: 保存目录（可选）
        delete_file_flag: 是否删除文件
        db: 数据库连接
        logger: 日志对象

    Returns:
        Tuple[bool, bool]: (是否成功, 是否跳过)
    """
    try:
        # 步骤1: 构建 HTML 文件路径
        html_file = html_dir / f"{registration_number}.html"
        if not html_file.exists():
            logger.warning(f"文件不存在: {html_file}")
            return False, True  # 失败，但跳过（文件不存在）

        # 步骤2: 查询数据库中现有的数据
        existing_data = get_institution_address_info(db, registration_number)

        # 步骤3: 读取 HTML 文件内容
        html_content = get_file_content(str(html_file), encoding="utf-8")

        # 步骤4: 解析 HTML 内容，提取结构化数据
        parsed_data = parse_from_html(html_content, registration_number)

        # 步骤5: 处理地址和省市区信息
        if parsed_data and "address" in parsed_data:
            parsed_address = parsed_data.get("address", "") or ""
            existing_address = (
                (existing_data.get("address", "") or "") if existing_data else ""
            )
            is_manual = existing_data.get("is_manual", 0) if existing_data else 0

            # 标准化地址字符串（去除首尾空白）用于比较
            parsed_address_normalized = parsed_address.strip()
            existing_address_normalized = existing_address.strip()

            # 比较解析出的地址和原有地址
            if parsed_address_normalized and (
                parsed_address_normalized != existing_address_normalized
            ):
                # 地址不一样，解析新的地址并更新省市区
                province, city, district = parse_address(parsed_address_normalized)
                # 将 None 转换为空字符串，以符合字典值类型要求
                parsed_data["province"] = province or ""
                parsed_data["city"] = city or ""
                parsed_data["district"] = district or ""
                # 地址有变化，设置 is_manual = 0
                parsed_data["is_manual"] = 0  # type: ignore[assignment]
                logger.debug(
                    f"地址已更新，重新解析省市区: registration_number={registration_number}, "
                    f"新地址={parsed_address_normalized}, province={parsed_data.get('province')}, "
                    f"city={parsed_data.get('city')}, district={parsed_data.get('district')}, "
                    f"is_manual=0"
                )
            else:
                # 地址一样或解析出的地址为空
                if existing_data:
                    # 如果 is_manual=1，保留原有的省市区信息，不更新
                    if is_manual == 1:
                        # 不更新 province、city、district，从 parsed_data 中移除这些字段（如果存在）
                        parsed_data.pop("province", None)
                        parsed_data.pop("city", None)
                        parsed_data.pop("district", None)
                        logger.debug(
                            f"地址未变化且 is_manual=1，保留原有省市区: registration_number={registration_number}, "
                            f"province={existing_data.get('province')}, "
                            f"city={existing_data.get('city')}, district={existing_data.get('district')}"
                        )
                    else:
                        # is_manual=0，使用原有的省市区信息
                        parsed_data["province"] = existing_data.get("province") or ""
                        parsed_data["city"] = existing_data.get("city") or ""
                        parsed_data["district"] = existing_data.get("district") or ""
                        logger.debug(
                            f"地址未变化，使用原有省市区: registration_number={registration_number}, "
                            f"province={parsed_data.get('province')}, "
                            f"city={parsed_data.get('city')}, district={parsed_data.get('district')}"
                        )

        # 步骤6: 更新数据库（更新解析出的字段）
        if parsed_data:
            update_cfdi_institution_data(db, registration_number, parsed_data)

        # 步骤7: 如果提供了 save_dir，复制文件到公共库目录
        if save_dir:
            try:
                save_dir.mkdir(parents=True, exist_ok=True)
                dest_file = save_dir / html_file.name
                shutil.copy2(html_file, dest_file)
                logger.debug(f"文件已复制到公共库: {dest_file}")
            except OSError as e:
                logger.error(f"复制文件到公共库失败: {e}")

        # 步骤8: 如果配置允许，删除下载的 HTML 文件
        if delete_file_flag:
            try:
                delete_file(str(html_file))
                logger.debug(f"文件已删除: {html_file}")
            except OSError as e:
                logger.warning(f"删除文件失败: {html_file}, error={e}")

        return True, False  # 成功

    except Exception as e:
        logger.error(
            f"处理机构数据失败: registration_number={registration_number}, error={e}",
            exc_info=True,
        )
        return False, False  # 失败


def worker_parser(
    html_dir: Path,
    database_path: str,
    save_dir: Optional[Path],
    delete_file_flag: bool,
    use_wal_mode: bool,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """解析所有 HTML 文件

    Args:
        html_dir: HTML 文件目录
        database_path: 数据库路径
        save_dir: 保存目录（可选）
        delete_file_flag: 是否删除文件
        use_wal_mode: 是否使用 WAL 模式
        logger: 日志对象

    Returns:
        Tuple[int, int]: (成功数量, 失败数量)
    """
    # 读取所有 HTML 文件
    html_files = list(html_dir.glob("*.html"))
    total_count = len(html_files)

    if total_count == 0:
        logger.info("没有需要处理的 HTML 文件")
        return 0, 0

    # 从文件名提取备案号（去掉 .html 后缀）
    registration_numbers = [f.stem for f in html_files]
    logger.info("HTML 文件读取完成，备案号数量 = %d", len(registration_numbers))

    # 创建进度条
    pbar = tqdm(
        total=total_count,
        desc="解析 HTML 文件",
        unit="条",
        ncols=120,
        position=0,
        leave=True,
    )

    success_count = 0
    error_count = 0

    try:
        # 创建数据库连接
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=False,
        )
        with closing(SQLiteClient(database_path, config)) as db:
            # 顺序处理每个备案号
            for registration_number in registration_numbers:
                try:
                    success, skipped = process_single_institution(
                        registration_number,
                        html_dir,
                        save_dir,
                        delete_file_flag,
                        db,
                        logger,
                    )

                    if skipped:
                        error_count += 1
                        logger.warning(
                            f"跳过处理: registration_number={registration_number}"
                        )
                    elif success:
                        success_count += 1
                        logger.info(
                            f"处理成功: registration_number={registration_number}"
                        )
                    else:
                        error_count += 1
                        logger.error(
                            f"处理失败: registration_number={registration_number}"
                        )

                    # 更新进度条
                    pbar.update(1)

                except (ValueError, OSError, sqlite3.Error) as e:
                    error_count += 1
                    logger.error(
                        f"处理异常: registration_number={registration_number}, error={e}",
                        exc_info=True,
                    )
                    pbar.update(1)

    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        pbar.close()

    return success_count, error_count
