"""CDE 数据抓取辅助函数模块

提供页面导航、文件名提取、页面保存等辅助功能。
"""

import os
import sys
import time
from pathlib import Path

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from playwright.sync_api import Page  # type: ignore


def navigate_to_detail_page(page: Page, target_url: str) -> Page:
    """
    访问目标网站，导航到详情页

    Args:
        page: Playwright 页面对象
        target_url: 目标网站的URL

    Returns:
        Page: 详情页页面对象
    """
    # 访问目标网站
    page.goto(target_url, wait_until="networkidle", timeout=60000)
    page.wait_for_load_state("networkidle")
    # TODO[1](健壮性): 进入后验证关键元素是否可见；失败时重试或刷新

    return page


def go_to_next_trial(page: Page, page_num: int) -> None:
    """
    跳转到指定的试验页面

    Args:
        page: Playwright 页面对象
        page_num: 目标页面序号
    """
    # 等待 gotopage 函数加载完成
    max_retries = 10
    refresh_count = 0  # 刷新重试次数
    max_refresh_retries = 2  # 最大刷新重试次数
    # TODO[2](可配置): 将上述重试/刷新参数接入 config.scraper 并支持不同页面策略

    for retry in range(max_retries):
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
                            time.sleep(1)  # 等待页面稳定
                            refresh_count += 1
                            continue  # 刷新后立即重试，不增加 retry 计数
                        except Exception as reload_error:
                            print(f"刷新页面失败: {reload_error}，继续等待...")
                    # 如果已经刷新过或刷新失败，等待后重试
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
                        time.sleep(1)  # 等待页面稳定
                        refresh_count += 1
                        continue  # 刷新后立即重试，不增加 retry 计数
                    except Exception as reload_error:
                        print(f"刷新页面失败: {reload_error}，继续等待...")
                # 如果已经刷新过或刷新失败，等待后重试
                print(f"尝试 {retry + 1}/{max_retries}: {e}, 等待后重试...")
                time.sleep(0.5)
            else:
                raise Exception(f"无法调用 gotopage({page_num}): {e}")

    # 等待页面加载完成
    page.wait_for_load_state("networkidle")
    time.sleep(1)
    # TODO[3](健壮性): 跳转后等待目标区域元素出现校验；必要时二次刷新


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
    # TODO[4](鲁棒性): 增加备用选择器与内容抽取策略（多行/截断/去噪）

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
        # TODO[5](鲁棒性): 文件名冲突时追加去重后缀（如 -1, -2 或哈希）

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
    # TODO[6](安全): 使用临时文件+原子重命名，降低部分写入导致文件损坏风险
    # TODO[7](扩展): 支持 gzip 压缩保存与去重（内容哈希）

    return str(filepath)
