"""文件操作工具模块

提供页面内容保存、文件名处理、HTML 文件列表获取与排序、解析后文件处理等（异步 API 与同步辅助）。
"""

import asyncio
import logging
import os
import shutil
from pathlib import Path
from typing import Any, List, Optional, Tuple

import aiofiles

from common.file import sanitize_filename


def handle_file_after_parsing(
    file: Path,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    logger: Optional[Any] = None,
) -> None:
    """解析后处理：可选备份到 save_dir，按配置删除源文件。"""
    try:
        if save_dir:
            try:
                save_path = Path(save_dir)
                save_path.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, save_path / file.name)
            except Exception as e:
                if logger:
                    logger.warning("保存文件失败: %s -> %s, 错误: %s", file, save_dir, e)
        if delete_source_file:
            try:
                os.remove(file)
            except Exception as e:
                if logger:
                    logger.warning("删除文件失败: %s, 错误: %s", file, e)
    except Exception as e:
        if logger:
            logger.warning("处理文件失败: %s, 错误: %s", file, e)


async def get_filename_async(page: Any) -> str:
    """从页面中获取并格式化文件名（异步）。优先从 collapseOne 获取，若无则从 collapseTwo 的 td 遍历。"""
    # 1) 优先从 #collapseOne 的 tr 第 1 行、td 第 2 列获取
    loc1 = page.locator("#collapseOne > div > table > tbody > tr:nth-child(1) > td:nth-child(2)")
    if await loc1.count() > 0:
        text = await loc1.first.text_content()
        if text:
            filename = text.strip()
            if filename:
                filename = sanitize_filename(filename)
                if filename:
                    return filename
    # 2) 否则从 #collapseTwo 的 td 列表遍历
    loc2 = page.locator("#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td")
    n = await loc2.count()
    for i in range(n):
        text = await loc2.nth(i).text_content()
        if text is None:
            continue
        filename = text.strip()
        if not filename:
            continue
        filename = sanitize_filename(filename)
        if filename:
            return filename
    return ""


async def save_page_async(page: Any, filename: str, save_dir: Path) -> str:
    """保存页面内容到文件（异步）。"""
    save_dir.mkdir(parents=True, exist_ok=True)
    content = await page.content()
    filepath = save_dir / f"{filename}.html"
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    return str(filepath)


def get_html_files(parser_path: Path) -> Optional[List[Path]]:
    """获取目录下全部 .html 文件（不递归）。"""
    try:
        if not parser_path.exists() or not parser_path.is_dir():
            return None
        return [f for f in parser_path.glob("*.html") if f.is_file()]
    except (FileNotFoundError, NotADirectoryError, OSError):
        return None


def sort_file_list(
    file_list: List[Path],
    sort_by: str = "name",
    sort_order: str = "asc",
) -> List[Path]:
    """对文件列表排序：mtime/size/name。"""
    if not file_list:
        return file_list
    if sort_by == "mtime":

        def _key_mtime(p: Path) -> float:
            try:
                return p.stat().st_mtime
            except (OSError, FileNotFoundError):
                return 0.0

        k = _key_mtime
    elif sort_by == "size":

        def _key_size(p: Path) -> int:
            try:
                return p.stat().st_size
            except (OSError, FileNotFoundError):
                return 0

        k = _key_size
    elif sort_by == "name":

        def _key_name(p: Path) -> str:
            return p.name.lower()

        k = _key_name
    else:
        return file_list
    try:
        return sorted(file_list, key=k, reverse=(sort_order == "desc"))
    except Exception:
        return file_list


def process_and_validate_file_list(
    file_list: Optional[List[Path]],
    logger: logging.Logger,
    sort_by: str = "name",
    sort_order: str = "asc",
) -> Optional[List[Path]]:
    """排序并校验文件列表；空或 None 返回 None。"""
    if file_list is None:
        return None
    if sort_by and sort_by != "none":
        file_list = sort_file_list(file_list, sort_by, sort_order)
        logger.info(
            "文件排序: sort_by=%s, sort_order=%s, 数量=%d",
            sort_by,
            sort_order,
            len(file_list),
        )
    if len(file_list) == 0:
        logger.info("没有文件需要处理")
        return None
    return file_list


async def flush_file_buffer(
    buffer: List[Tuple[str, str]],
    save_dir: Path,
    logger: logging.Logger,
    range_id: str,
) -> None:
    """使用 aiofiles 将缓冲中的文件批量写入磁盘。

    Args:
        buffer: 列表，元素为 (filename, html_content)
    """
    if not buffer:
        return

    save_dir.mkdir(parents=True, exist_ok=True)

    async def _write_one(name: str, content: str) -> None:
        filepath = save_dir / f"{name}.html"
        try:
            async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
                await f.write(content)
        except Exception as e:  # noqa: BLE001
            logger.error(
                "任务 %s: 写入文件失败: %s，错误: %s",
                range_id,
                filepath,
                e,
            )

    await asyncio.gather(*[_write_one(name, html) for name, html in buffer])
