"""CHICTR 页面下载任务处理模块

提供线程级别的页面下载逻辑，包括页面下载、文件保存等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict

from playwright.sync_api import sync_playwright

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
)
from common.sqlite import SQLiteClient

from spiders.ctr.download.store import (
    get_chictr_trials_unparsed_data,
    update_chictr_trials_is_parsed,
)

# 创建 logger（将在 process_trials_range 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def process_trials_range(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    config: Dict,
) -> Dict:
    """处理指定范围的试验数据

    每个线程创建一个浏览器实例，按分页处理数据。
    每批数据一次性打开所有标签页，逐个切换到标签下载后关闭。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        config: 配置字典

    Returns:
        dict: 处理结果
    """
    logger.info(f"线程 {thread_id} 开始处理：索引 {start_index} 到 {end_index - 1}")

    # 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    thread_db = SQLiteClient(database_path)
    thread_db.conn.execute("PRAGMA busy_timeout = 30000")
    logger.info(f"线程 {thread_id} 数据库连接已创建")

    # 分页大小（每批处理的记录数）
    page_size = 10

    # 在线程中创建独立的 playwright 实例和浏览器（整个线程生命周期内复用）
    download_config = config.get("download", {})
    with sync_playwright() as playwright:
        # 创建浏览器
        browser = create_browser(
            playwright,
            headless=download_config.get("headless", True),
            slow_mo=download_config.get("slow_mo", 500),
        )
        logger.info(f"线程 {thread_id} 浏览器已创建")

        # 创建浏览器上下文
        user_agent = download_config.get("user_agent")
        context = create_browser_context(
            browser,
            viewport_width=download_config.get("viewport_width", 1920),
            viewport_height=download_config.get("viewport_height", 1080),
            user_agent=user_agent if user_agent else None,
            locale=download_config.get("locale", "zh-CN"),
            timezone_id=download_config.get("timezone", "Asia/Shanghai"),
            permissions=download_config.get("permissions", ["geolocation"]),
        )
        logger.info(f"线程 {thread_id} 浏览器上下文已创建")

        try:
            total_processed = 0
            total_success = 0
            total_error = 0

            # 获取该范围的数据
            limit = end_index - start_index
            offset = start_index
            all_trials = get_chictr_trials_unparsed_data(
                thread_db, limit=limit, offset=offset
            )
            total_count = len(all_trials)

            logger.info(f"线程 {thread_id} 获取到 {total_count} 条数据")

            if total_count == 0:
                return {
                    "thread_id": thread_id,
                    "start_index": start_index,
                    "end_index": end_index,
                    "total_processed": 0,
                    "success_count": 0,
                    "error_count": 0,
                    "status": "completed",
                }

            # 按分页处理数据
            for page_start in range(0, total_count, page_size):
                page_end = min(page_start + page_size, total_count)
                page_trials = all_trials[page_start:page_end]
                page_num = (page_start // page_size) + 1

                logger.info(
                    f"线程 {thread_id} 开始处理第 {page_num} 批数据 "
                    f"（索引 {page_start} 到 {page_end - 1}，共 {len(page_trials)} 条）"
                )

                # 一次性打开所有标签页
                pages = []
                for registration_number, trial_id in page_trials:
                    url = f"{base_url}?proj={trial_id}"
                    # 在新标签页中打开
                    page = context.new_page()
                    pages.append((registration_number, trial_id, page))
                    # 导航到页面（不等待加载完成，让所有页面并行加载）
                    page.goto(url, wait_until="domcontentloaded")

                logger.info(
                    f"线程 {thread_id} 第 {page_num} 批已打开 {len(pages)} 个标签页"
                )

                # 等待所有页面加载完成
                for registration_number, trial_id, page in pages:
                    try:
                        page.wait_for_load_state("networkidle", timeout=30000)
                    except Exception:
                        pass  # 如果超时，继续处理

                # 切换到第一个标签，逐个处理
                for idx, (registration_number, trial_id, page) in enumerate(pages, 1):
                    try:
                        # 切换到当前标签页
                        page.bring_to_front()
                        logger.info(
                            f"线程 {thread_id} 切换到第 {page_num} 批第 {idx} 个标签："
                            f"注册号={registration_number}, ID={trial_id}"
                        )

                        # 确保页面已加载完成
                        try:
                            page.wait_for_load_state("networkidle", timeout=10000)
                        except Exception:
                            pass  # 如果已加载完成或超时，继续处理

                        # 获取页面源码
                        content = page.content()

                        # 创建保存文件路径
                        filename = f"{registration_number}_{trial_id}.html"
                        file_path = download_path / filename

                        # 保存到文件
                        file_path.write_text(content, encoding="utf-8")

                        # 更新数据库，标记为已解析
                        update_chictr_trials_is_parsed(
                            thread_db, registration_number, 1
                        )
                        total_success += 1
                        logger.info(
                            f"线程 {thread_id} 下载成功：注册号={registration_number}, "
                            f"ID={trial_id}, 文件={file_path}"
                        )

                        total_processed += 1

                    except Exception as e:
                        total_error += 1
                        logger.error(
                            f"线程 {thread_id} 下载失败：注册号={registration_number}, "
                            f"ID={trial_id}, 错误={e}"
                        )

                    finally:
                        # 关闭当前标签页
                        try:
                            page.close()
                            logger.info(
                                f"线程 {thread_id} 第 {page_num} 批第 {idx} 个标签已关闭"
                            )
                        except Exception:
                            pass

                logger.info(
                    f"线程 {thread_id} 第 {page_num} 批处理完成："
                    f"成功 {len([p for p in pages if p])} 条"
                )

            result = {
                "thread_id": thread_id,
                "start_index": start_index,
                "end_index": end_index,
                "total_processed": total_processed,
                "success_count": total_success,
                "error_count": total_error,
                "status": "completed",
            }

            logger.info(
                f"线程 {thread_id} 完成：处理了 {total_processed} 条，"
                f"成功 {total_success} 条，失败 {total_error} 条"
            )

            return result

        finally:
            # 清理浏览器资源
            try:
                context.close()
                browser.close()
                logger.info(f"线程 {thread_id} 浏览器资源已清理")
            except Exception:
                pass

    # 关闭数据库连接（在整个线程处理完成后统一关闭）
    try:
        thread_db.close()
        logger.info(f"线程 {thread_id} 数据库连接已关闭")
    except Exception:
        pass
