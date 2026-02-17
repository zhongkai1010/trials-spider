"""国家/区划代码 run 模块.

职责：
1. 加载配置和初始化
2. 检查今日 HTML 文件是否已存在
3. 打开 web_url 链接，保存到 download_dir 配置目录
4. 解析 download_dir 目录的文件，预组织数据（暂空）
5. 写入数据库（暂空）
6. 汇总结果
"""

import logging
from configparser import ConfigParser
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional

from playwright.sync_api import sync_playwright

from common.database import SQLiteClient
from common.worker import worker_run
from database.region_country_code import upsert_region_country_code_many
from utils.browser import open_url_and_get_page
from utils.config import load_country_code_config
from utils.parser_country_code import parse_html_to_list


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """国家/区划代码主流程."""
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        country_code_config = load_country_code_config(config, logger)
        # 步骤1中校验关键配置参数
        web_url = (country_code_config.web_url or "").strip()
        if not web_url:
            logger.error("  web_url 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        download_dir_str = (country_code_config.download_dir or "").strip()
        if not download_dir_str:
            logger.error("  download_dir 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
        download_dir = Path(download_dir_str).resolve()
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 检查今日 HTML 文件是否已存在, 已存在则跳过后续步骤

    logger.info("步骤2: 检查今日 HTML 文件是否已存在")
    today_str = date.today().strftime("%Y%m%d")
    html_filename = f"{today_str}.html"
    html_filepath = download_dir / html_filename

    if html_filepath.exists():
        logger.info("  今日文件已存在, 路径: %s, 跳过后续步骤", html_filepath)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 打开 web_url 链接，保存到 download_dir

    logger.info("步骤3: 打开 web_url 链接，保存到 download_dir")
    try:
        with sync_playwright() as playwright:
            browser, context, page = open_url_and_get_page(
                playwright, web_url, country_code_config, logger
            )
            try:
                download_dir.mkdir(parents=True, exist_ok=True)
                html_filepath.write_text(page.content(), encoding="utf-8")
                logger.info("  已保存至 %s", html_filepath)
            finally:
                context.close()
                browser.close()
    except Exception as e:
        logger.error("  打开页面或保存失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 解析 download_dir 目录的文件，预组织数据

    logger.info("步骤4: 解析 download_dir 目录的文件，预组织数据")
    rows: list = []
    try:
        html_files = sorted(download_dir.glob("*.html"), key=lambda p: p.name, reverse=True)
        if not html_files:
            logger.warning("  download_dir 下无 html 文件: %s", download_dir)
        else:
            latest_html = html_files[0]
            html_content = latest_html.read_text(encoding="utf-8")
            rows = parse_html_to_list(
                html_content,
                web_url,
                logger,
                download_icon_to_base64=False,
            )
            logger.info("  解析文件 %s，得到 %d 条记录", latest_html.name, len(rows))
    except Exception as e:
        logger.error("  解析失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}
    total = len(rows)
    inserted = 0
    skipped = 0
    error = 0
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 写入数据库（按中文简称唯一，有则更新，无则新增）

    logger.info("步骤5: 写入数据库（中文简称唯一，有则更新，无则新增）")
    try:
        db = SQLiteClient(country_code_config.database_path, country_code_config)
        try:
            n_ins, n_upd = upsert_region_country_code_many(db, rows)
            inserted = n_ins
            skipped = n_upd
            logger.info("  新增: %d, 更新: %d", inserted, skipped)
        finally:
            db.close()
    except Exception as e:
        logger.error("  写入数据库失败: %s", e, exc_info=True)
        error = 1
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  总处理条数: %d, 新增: %d, 更新: %d, 错误: %d", total, inserted, skipped, error)
    logger.info("-" * 60)

    return {
        "ok": error == 0,
        "total": total,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }

    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口, 供 worker_mian_run / worker_main 调用."""
    return worker_run(section, config, run_func=_run, logger=logger)
