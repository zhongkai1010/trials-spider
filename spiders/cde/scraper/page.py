"""CDE 数据抓取页面处理模块

提供单个页面的处理逻辑，包括页面打开、文件保存等。
"""

import os
import sys
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from spiders.cde.scraper.core.log import format_page_error, format_page_saved
from spiders.cde.scraper.core.utils import get_filename, save_page

logger = logging.getLogger(__name__)


def process_single_page(
    page: Page,
    page_num: int,
    save_dir: Path,
    thread_id: int,
    start_page: int,
    end_page: int,
    page_timeout: int,
) -> bool:
    """
    处理单个页面（提取文件名、保存文件）

    Args:
        page: Playwright 页面对象
        page_num: 当前页面号
        save_dir: 保存目录路径（Path 对象）
        thread_id: 线程ID
        start_page: 起始页面号（用于日志）
        end_page: 结束页面号（用于日志）
        page_timeout: 页面超时时间（毫秒）

    Returns:
        bool: 是否成功处理
    """
    try:
        # 步骤1: 设置页面超时时间
        page.set_default_timeout(page_timeout)
        # TODO[1](健壮性): 对关键步骤添加单页级别的重试（有限次数+退避）

        # 步骤2: 从页面中提取文件名（通过页面元素定位）
        filename = get_filename(page)
        # TODO[2](健壮性): 若文件名为空/过长/包含非法字符，生成回退文件名（含页码与时间戳）

        # 步骤3: 保存页面内容到文件
        filepath = save_page(
            page,
            filename,
            save_dir,
        )
        # TODO[3](性能): 可选开启 gzip 压缩保存大页面；或仅保存关键片段

        # 步骤4: 确保 filepath 是绝对路径（用于日志记录）
        filepath_abs = str(Path(filepath).resolve())

        # 步骤5: 记录页面保存成功的日志信息（使用绝对路径）
        logger.info(
            format_page_saved(thread_id, start_page, end_page, page_num, filepath_abs)
        )

        return True

    except (TimeoutError, RuntimeError, ValueError) as e:
        # 步骤7: 捕获页面处理异常，记录错误日志
        logger.error(format_page_error(thread_id, page_num, e))
        return False
    # TODO[4](可观测性): 为每个页面处理采集耗时指标（提取/保存/总计）
