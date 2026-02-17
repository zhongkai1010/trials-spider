"""采集全国行政区划信息 run 模块.

职责:
1. 加载配置和初始化
2. 检查今日 HTML 文件是否已存在
3. 打开网页连接, 按配置保证 download_dir 存在, 保存为 YYYYMMDD.html
4. 读取该文件内容, 解析网页得到列表数据
5. 根据列表数据写入 region_xzqh_mca 表
6. 汇总结果
"""

import logging
from configparser import ConfigParser
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional

from playwright.sync_api import sync_playwright

from common.browser import load_browser_config
from common.database import SQLiteClient
from common.worker import worker_run
from database.region_xzqh_mca import insert_region_xzqh_mca_many
from utils.browser import open_url_and_get_page
from utils.config import load_xzqh_mca_config
from utils.parser_xzqh import parse_html_to_list


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """采集全国行政区划信息主流程."""
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        xzqh_config = load_xzqh_mca_config(config, logger)
        browser_config = load_browser_config(config, logger)

        # 步骤1中校验关键配置参数
        web_url = (xzqh_config.web_url or "").strip()
        if not web_url:
            logger.error("  web_url 未配置")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

        download_dir_str = (xzqh_config.download_dir or "").strip()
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

    # region 步骤3: 打开网页并保存 HTML

    logger.info("步骤3: 打开网页连接, 加载完成后保存至 download_dir")
    try:
        with sync_playwright() as playwright:
            browser, context, page = open_url_and_get_page(playwright, web_url, browser_config, logger)
            try:
                download_dir.mkdir(parents=True, exist_ok=True)
                html_filepath.write_text(page.content(), encoding="gbk")
                logger.info("  已保存至 %s", html_filepath)
            finally:
                context.close()
                browser.close()
    except Exception as e:
        logger.error("  打开页面或保存失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 读取并解析 HTML

    logger.info("步骤4: 读取文件内容, 解析网页")
    rows = []
    try:
        if not html_filepath.exists():
            logger.warning("  文件不存在: %s", html_filepath)
        else:
            html_content = html_filepath.read_text(encoding="gbk")
            rows = parse_html_to_list(html_content, logger)
            logger.info("  解析得到 %d 条记录", len(rows))
    except Exception as e:
        logger.error("  读取或解析失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 写入数据库

    logger.info("步骤5: 根据列表数据写入 region_xzqh_mca 表")
    inserted = 0
    error = 0
    if rows:
        try:
            db = SQLiteClient(xzqh_config.database_path, xzqh_config)
            try:
                inserted = insert_region_xzqh_mca_many(db, rows)
                logger.info("  写入 %d 条", inserted)
            finally:
                db.close()
        except Exception as e:
            logger.error("  写入数据库失败: %s", e, exc_info=True)
            error = 1
    else:
        logger.info("  无数据，跳过写入")
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    total = len(rows)
    logger.info("  总解析条数: %d", total)
    logger.info("  成功写入: %d, 错误: %d", inserted, error)

    return {
        "ok": error == 0,
        "total": total,
        "inserted": inserted,
        "skipped": 0,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口, 供 worker_mian_run / worker_main 调用."""
    return worker_run(section, config, run_func=_run, logger=logger)
