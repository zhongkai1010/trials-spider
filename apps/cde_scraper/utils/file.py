"""文件操作工具模块

提供页面内容保存等功能。
"""

from pathlib import Path

from playwright.sync_api import Page  # type: ignore


def save_page(
    page: Page,
    filename: str,
    save_dir: Path,
) -> str:
    """
    保存页面内容到文件。

    Args:
        page: Playwright 页面对象
        filename: 文件名（不含扩展名）
        save_dir: 保存目录路径（Path 对象）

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
