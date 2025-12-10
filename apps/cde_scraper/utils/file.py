"""文件操作工具模块

提供页面内容保存、文件名处理等功能。
"""

import re
from pathlib import Path

from playwright.sync_api import Page  # type: ignore

# =============================================================================
# 文件名处理常量
# =============================================================================

# 文件名中需要替换的特殊字符（Windows 和 Unix 系统不支持的字符）
FILENAME_INVALID_CHARS = ["/", "\\", ":", "*", "?", '"', "<", ">", "|"]

# 文件名最大长度限制
FILENAME_MAX_LENGTH = 100

# 替换字符
FILENAME_REPLACEMENT_CHAR = "-"


def save_page(
    page: Page,
    filename: str,
    save_dir: Path,
) -> str:
    """
    保存页面内容到文件。

    将 Playwright 页面对象的 HTML 内容保存到指定目录下的 HTML 文件中。
    如果保存目录不存在，会自动创建（包括所有父目录）。

    Args:
        page: Playwright 页面对象，包含要保存的页面内容
        filename: 文件名（不含扩展名），会自动添加 .html 扩展名
        save_dir: 保存目录路径（Path 对象），可以是相对路径或绝对路径

    Returns:
        str: 保存的文件路径（绝对路径的字符串形式）

    Raises:
        PermissionError: 当没有权限创建目录或写入文件时抛出
        OSError: 当文件系统操作失败时抛出（如磁盘空间不足、路径无效等）
        RuntimeError: 当 Playwright 页面对象无效或无法获取内容时抛出

    Example:
        >>> from pathlib import Path
        >>> from playwright.sync_api import Page
        >>>
        >>> # 保存页面到指定目录
        >>> save_dir = Path("./data/html")
        >>> filepath = save_page(page, "trial_001", save_dir)
        >>> print(f"文件已保存到: {filepath}")
        # 输出: 文件已保存到: D:/projects/spider-trials/data/html/trial_001.html

    Note:
        - 文件名会自动添加 .html 扩展名
        - 文件以 UTF-8 编码保存
        - 如果目录已存在，不会报错
        - 返回的是文件的绝对路径字符串
    """
    # 确保保存目录存在
    save_dir.mkdir(parents=True, exist_ok=True)

    # 获取页面源码并保存
    page_content = page.content()
    filepath = save_dir / f"{filename}.html"

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(page_content)

    return str(filepath)


def sanitize_filename(filename: str) -> str:
    """
    清理文件名，移除不安全字符。

    将文件名中的特殊字符替换为安全字符，并限制文件名长度。
    确保文件名可以在 Windows 和 Unix 系统上安全使用。

    Args:
        filename: 原始文件名

    Returns:
        str: 清理后的文件名

    Example:
        >>> sanitize_filename("test/file:name*.html")
        'test-file-name-.html'
        >>> sanitize_filename("a" * 200)
        'a' * 100  # 限制为最大长度
    """
    if not filename:
        return ""

    # 替换特殊字符
    for char in FILENAME_INVALID_CHARS:
        filename = filename.replace(char, FILENAME_REPLACEMENT_CHAR)

    # 移除控制字符
    filename = re.sub(r"[\x00-\x1f\x7f]", FILENAME_REPLACEMENT_CHAR, filename)

    # 限制长度并去除首尾空白
    filename = filename.strip()[:FILENAME_MAX_LENGTH]

    return filename


def get_filename(page: Page) -> str:
    """
    从页面中获取并格式化文件名。

    从页面的特定位置提取文件名，并自动清理不安全字符。

    Args:
        page: Playwright 页面对象

    Returns:
        str: 格式化后的文件名，已去除特殊字符。如果未找到文件名，返回空字符串。

    Example:
        >>> from playwright.sync_api import Page
        >>> filename = get_filename(page)
        >>> print(filename)
        '临床试验名称'
    """
    all_elements = page.locator(
        "#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td"
    ).all()

    for elem in all_elements:
        text = elem.text_content()
        if text is None:
            continue

        filename = text.strip()
        if not filename:
            continue

        # 使用 sanitize_filename 函数清理文件名
        filename = sanitize_filename(filename)

        if filename:
            return filename

    return ""
