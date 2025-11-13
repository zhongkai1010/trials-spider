"""CDE 数据抓取辅助函数模块

提供页面导航、文件名提取、页面保存等辅助功能。
"""

import os
import sys
import time
import threading
from pathlib import Path
from typing import Optional

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from playwright.sync_api import Page  # type: ignore

import logging

logger = logging.getLogger(__name__)


def compute_speed_eta(
    done: int, total: int, start_time: float, now_ts: float | None = None
) -> tuple[float, int]:
    """
    基于已完成数量/总量与起始时间计算速率与预计剩余秒数

    Args:
        done: 已完成数量
        total: 总数量（可为0）
        start_time: 起始时间戳（time.time()）
        now_ts: 当前时间戳（可选，为空时取 time.time()）

    Returns:
        (speed, eta_sec): speed 单位为 每秒完成数量；eta_sec 为预计剩余秒数（向下取整）
    """
    import time as _t

    now_v = now_ts if now_ts is not None else _t.time()
    elapsed = max(1e-6, now_v - start_time)
    speed = float(done) / elapsed
    remain = max(0, int((total - done))) if total else 0
    eta_sec = int(remain / speed) if speed > 0 else 0
    return speed, eta_sec


def build_postfix_cn(
    stats: dict, done: int, total: int, tip: str = "", now_ts: float | None = None
) -> str:
    """
    组装中文进度条后缀字符串（不做任何日志输出，仅返回字符串）

    Args:
        stats: 抓取统计字典，包含 success/fail/skip/start_time
        done: tqdm 已完成数量（通常为 pages_pbar.n）
        total: tqdm 总数量（通常为 pages_pbar.total）
        tip: 额外提示（如"翻页失败""异常"），可为空
        now_ts: 当前时间戳（可选）

    Returns:
        str: 中文后缀字符串
    """
    start_time = float(stats.get("start_time", 0.0))
    speed, eta_sec = compute_speed_eta(done, total, start_time, now_ts=now_ts)
    base = (
        f"成功={int(stats.get('success', 0))} "
        f"失败={int(stats.get('fail', 0))} "
        f"跳过={int(stats.get('skip', 0))} "
        f"速率={speed:.2f}页/秒 预计剩余={eta_sec:.0f}秒"
    )
    return f"{base} {tip}" if tip else base


def incr_stats(stats: dict, key: str, delta: int = 1) -> int:
    """
    对统计字典中某个键进行累加计数（不做日志输出）。

    Args:
        stats: 统计字典
        key: 计数字段名（如 success/fail/skip/retry）
        delta: 增量，默认 +1

    Returns:
        int: 累加后的值
    """
    value = int(stats.get(key, 0)) + int(delta)
    stats[key] = value
    return value


def update_pbar_postfix(
    pages_pbar, stats: dict | None, pbar_lock, tip: str = ""
) -> None:
    """
    线程安全地更新 tqdm 进度条的后缀展示（不写日志）。

    Args:
        pages_pbar: tqdm 进度条实例
        stats: 抓取统计字典（包含 start_time、success/fail/skip 等键）
        pbar_lock: 线程锁（可为 None）；存在时加锁更新
        tip: 附加提示（可选）
    """
    if pages_pbar is None or stats is None:
        return

    if pbar_lock is not None:
        try:
            pbar_lock.acquire()
            done = pages_pbar.n
            total = pages_pbar.total or 0
            postfix = build_postfix_cn(stats, done, total, tip=tip)
            pages_pbar.set_postfix_str(postfix, refresh=False)
        finally:
            try:
                pbar_lock.release()
            except Exception:
                pass
    else:
        done = pages_pbar.n
        total = pages_pbar.total or 0
        postfix = build_postfix_cn(stats, done, total, tip=tip)
        pages_pbar.set_postfix_str(postfix, refresh=False)


def navigate_to_detail_page(page: Page, target_url: str) -> Page:
    """
    访问目标网站，导航到详情页

    Args:
        page: Playwright 页面对象
        target_url: 目标网站的URL

    Returns:
        Page: 详情页页面对象

    Raises:
        Exception: 如果导航失败，抛出异常
    """
    try:
        # 访问目标网站
        page.goto(target_url, wait_until="networkidle", timeout=60000)
        page.wait_for_load_state("networkidle")
        # 导航成功，返回页面对象
        return page
    except Exception as e:
        logger.error(f"导航到 {target_url} 失败: {e}")
        raise Exception(f"导航到 {target_url} 失败: {e}") from e


def go_to_next_trial(
    page: Page,
    page_num: int,
    max_retries: int = 10,
    max_refresh_retries: int = 2,
    shutdown_event: Optional[threading.Event] = None,
) -> None:
    """
    跳转到指定的试验页面

    Args:
        page: Playwright 页面对象
        page_num: 目标页面序号
        max_retries: 最大重试次数（默认 10）
        max_refresh_retries: 最大刷新重试次数（默认 2）
        shutdown_event: 优雅退出的事件（可选）

    Raises:
        Exception: 如果所有重试策略都失败，抛出异常
        KeyboardInterrupt: 如果接收到中断信号
    """
    refresh_count = 0  # 刷新重试次数

    for retry in range(max_retries):
        if shutdown_event and shutdown_event.is_set():
            raise KeyboardInterrupt("接收到中断信号，退出翻页")

        try:
            # 检查 gotopage 函数是否存在
            result = page.evaluate("typeof gotopage !== 'undefined'")
            if result:
                # 执行 gotopage(page_num) 脚本
                page.evaluate(f"gotopage({page_num})")
                # 成功执行，重置刷新计数
                refresh_count = 0
                break
            else:
                # gotopage 函数不存在
                if retry < max_retries - 1:
                    # 尝试刷新页面（最多刷新 max_refresh_retries 次）
                    if refresh_count < max_refresh_retries:
                        try:
                            print(
                                f"尝试 {retry + 1}/{max_retries}: gotopage 函数未找到，刷新页面后重试..."
                            )
                            page.reload(wait_until="networkidle", timeout=60000)
                            page.wait_for_load_state("networkidle")
                            if shutdown_event and shutdown_event.is_set():
                                raise KeyboardInterrupt
                            time.sleep(1)  # 等待页面稳定
                            refresh_count += 1
                            continue  # 刷新后立即重试，不增加 retry 计数
                        except Exception as reload_error:
                            print(f"刷新页面失败: {reload_error}，继续等待...")
                    # 如果已经刷新过或刷新失败，等待后重试
                    if shutdown_event and shutdown_event.is_set():
                        raise KeyboardInterrupt
                    time.sleep(0.5)
                else:
                    raise Exception("gotopage 函数未在页面上找到")
        except Exception as e:
            # 执行 gotopage 失败
            if retry < max_retries - 1:
                # 尝试刷新页面（最多刷新 max_refresh_retries 次）
                if refresh_count < max_refresh_retries:
                    try:
                        print(f"尝试 {retry + 1}/{max_retries}: {e}, 刷新页面后重试...")
                        page.reload(wait_until="networkidle", timeout=60000)
                        page.wait_for_load_state("networkidle")
                        if shutdown_event and shutdown_event.is_set():
                            raise KeyboardInterrupt
                        time.sleep(1)  # 等待页面稳定
                        refresh_count += 1
                        continue  # 刷新后立即重试，不增加 retry 计数
                    except Exception as reload_error:
                        print(f"刷新页面失败: {reload_error}，继续等待...")
                # 如果已经刷新过或刷新失败，等待后重试
                print(f"尝试 {retry + 1}/{max_retries}: {e}, 等待后重试...")
                if shutdown_event and shutdown_event.is_set():
                    raise KeyboardInterrupt
                time.sleep(0.5)
            else:
                raise Exception(f"无法调用 gotopage({page_num}): {e}")

    # 等待页面加载完成
    if shutdown_event and shutdown_event.is_set():
        raise KeyboardInterrupt("接收到中断信号，退出等待")
    page.wait_for_load_state("networkidle")
    if shutdown_event and shutdown_event.is_set():
        raise KeyboardInterrupt
    time.sleep(1)


def get_filename(page: Page) -> str:
    """
    获取并格式化文件名

    Args:
        page: Playwright 页面对象

    Returns:
        str: 格式化后的文件名，已去除特殊字符
    """
    all_elements = page.locator(
        "#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td"
    ).all()

    for elem in all_elements:
        text = elem.text_content()
        if text is None:
            continue

        filename = text.strip()

        # 清理文件名，去除特殊字符
        filename = filename.replace("/", "-").replace("\\", "-").replace(":", "-")
        filename = filename.replace("*", "-").replace("?", "-").replace('"', "-")
        filename = filename.replace("<", "-").replace(">", "-").replace("|", "-")
        filename = filename.strip()[:100]  # 限制文件名长度

        return filename
    return ""


def save_page(
    page: Page,
    filename: str,
    save_dir: Path,
) -> str:
    """
    保存页面内容到文件

    Args:
        page: Playwright 页面对象
        filename: 文件名（不含扩展名）
        save_dir: 保存目录路径（Path 对象，已在 config.py 中处理为绝对路径）

    Returns:
        str: 保存的文件路径
    """
    # 确保保存目录存在
    save_dir.mkdir(parents=True, exist_ok=True)

    # 获取页面源码并保存
    page_content = page.content()
    filepath = save_dir / f"{filename}.html"

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(page_content)

    return str(filepath)
