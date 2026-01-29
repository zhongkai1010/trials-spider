"""文件公共处理工具模块

提供文件操作的通用函数，包括：
- 获取完整路径（绝对路径）
- 获取指定目录文件列表
- 获取指定文件内容
- 删除文件
- 移动文件
- 路径和文件名安全性验证（防止路径遍历攻击）
"""

import asyncio
import logging
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import aiofiles


def get_full_path(path: str) -> Path:
    """获取文件的完整路径（绝对路径）

    Args:
        path: 文件或目录路径（相对路径或绝对路径）

    Returns:
        Path: 绝对路径对象

    Raises:
        ValueError: 如果路径为空

    Example:
        >>> get_full_path("file.txt")
        Path('/absolute/path/to/file.txt')
        >>> get_full_path("/absolute/path/file.txt")
        Path('/absolute/path/file.txt')
    """
    if not path:
        raise ValueError("路径不能为空")

    path_obj = Path(path)

    # 如果是绝对路径，直接返回
    if path_obj.is_absolute():
        return path_obj.resolve()

    # 如果是相对路径，相对于当前工作目录解析
    return (Path.cwd() / path).resolve()


def get_file_list(
    directory: str,
    pattern: Optional[str] = None,
    recursive: bool = False,
    only_files: bool = True,
) -> List[Path]:
    """获取指定目录的文件列表

    Args:
        directory: 目录路径（相对路径或绝对路径）
        pattern: 文件名模式（glob 模式），例如 "*.txt", "*.html"
        recursive: 是否递归搜索子目录（默认 False）
        only_files: 是否只返回文件（不包括目录，默认 True）

    Returns:
        List[Path]: 文件路径列表

    Raises:
        ValueError: 如果目录路径为空
        NotADirectoryError: 如果路径不是目录

    Example:
        >>> get_file_list("files", "*.html")
        [Path('files/file1.html'), Path('files/file2.html')]
        >>> get_file_list("files", recursive=True)
        [Path('files/file1.html'), Path('files/subdir/file2.html')]
    """
    if not directory:
        raise ValueError("目录路径不能为空")

    dir_path = get_full_path(directory)

    if not dir_path.exists():
        raise FileNotFoundError(f"目录不存在: {dir_path}")

    if not dir_path.is_dir():
        raise NotADirectoryError(f"路径不是目录: {dir_path}")

    files = []

    if pattern:
        # 使用 glob 模式搜索
        if recursive:
            files = list(dir_path.rglob(pattern))
        else:
            files = list(dir_path.glob(pattern))
    else:
        # 不使用模式，列出所有内容
        if recursive:
            files = list(dir_path.rglob("*"))
        else:
            files = list(dir_path.iterdir())

    # 如果只返回文件，过滤掉目录
    if only_files:
        files = [f for f in files if f.is_file()]

    # 排序后返回
    return sorted(files)


def get_file_content(file_path: str, encoding: str = "utf-8") -> str:
    """获取指定文件的内容

    Args:
        file_path: 文件路径（相对路径或绝对路径）
        encoding: 文件编码（默认 "utf-8"）

    Returns:
        str: 文件内容

    Raises:
        ValueError: 如果文件路径为空
        FileNotFoundError: 如果文件不存在
        IsADirectoryError: 如果路径是目录而不是文件

    Example:
        >>> content = get_file_content("file.txt")
        >>> print(content)
        '文件内容...'
    """
    if not file_path:
        raise ValueError("文件路径不能为空")

    file_path_obj = get_full_path(file_path)

    if not file_path_obj.exists():
        raise FileNotFoundError(f"文件不存在: {file_path_obj}")

    if file_path_obj.is_dir():
        raise IsADirectoryError(f"路径是目录而不是文件: {file_path_obj}")

    try:
        with open(file_path_obj, "r", encoding=encoding) as f:
            return f.read()
    except UnicodeDecodeError as e:
        raise ValueError(f"文件编码错误（尝试使用 {encoding} 编码）: {e}")


def delete_file(file_path: str) -> bool:
    """删除文件

    Args:
        file_path: 文件路径（相对路径或绝对路径）

    Returns:
        bool: 是否删除成功（True 表示成功，False 表示文件不存在）

    Raises:
        ValueError: 如果文件路径为空
        IsADirectoryError: 如果路径是目录而不是文件
        PermissionError: 如果没有删除权限

    Example:
        >>> delete_file("file.txt")
        True
        >>> delete_file("nonexistent.txt")
        False
    """
    if not file_path:
        raise ValueError("文件路径不能为空")

    file_path_obj = get_full_path(file_path)

    if not file_path_obj.exists():
        return False

    if file_path_obj.is_dir():
        raise IsADirectoryError(f"路径是目录而不是文件: {file_path_obj}")

    try:
        file_path_obj.unlink()
        return True
    except PermissionError as e:
        raise PermissionError(f"没有删除权限: {e}")


def move_file(source: str, destination: str, overwrite: bool = False) -> Path:
    """移动文件（重命名文件）

    Args:
        source: 源文件路径（相对路径或绝对路径）
        destination: 目标文件路径（相对路径或绝对路径）
        overwrite: 如果目标文件存在，是否覆盖（默认 False）

    Returns:
        Path: 移动后的文件路径

    Raises:
        ValueError: 如果文件路径为空
        FileNotFoundError: 如果源文件不存在
        FileExistsError: 如果目标文件已存在且 overwrite=False
        IsADirectoryError: 如果源路径或目标路径是目录

    Example:
        >>> move_file("file.txt", "backup/file.txt")
        Path('backup/file.txt')
        >>> move_file("old.txt", "new.txt", overwrite=True)
        Path('new.txt')
    """
    if not source:
        raise ValueError("源文件路径不能为空")

    if not destination:
        raise ValueError("目标文件路径不能为空")

    source_path = get_full_path(source)
    dest_path = get_full_path(destination)

    if not source_path.exists():
        raise FileNotFoundError(f"源文件不存在: {source_path}")

    if source_path.is_dir():
        raise IsADirectoryError(f"源路径是目录而不是文件: {source_path}")

    # 如果目标路径是目录，在目录下使用源文件名
    if dest_path.is_dir():
        dest_path = dest_path / source_path.name
    else:
        # 确保目标文件的父目录存在
        dest_path.parent.mkdir(parents=True, exist_ok=True)

    # 检查目标文件是否存在
    if dest_path.exists():
        if overwrite:
            # 如果是目录，不能覆盖
            if dest_path.is_dir():
                raise IsADirectoryError(f"目标路径是目录: {dest_path}")
            dest_path.unlink()
        else:
            raise FileExistsError(f"目标文件已存在: {dest_path}")

    # 执行移动操作
    shutil.move(str(source_path), str(dest_path))

    return dest_path


def validate_path_safety(path: Path, base_dir: Optional[Path] = None) -> Tuple[bool, str]:
    """验证路径安全性，防止路径遍历攻击

    优化点 #19 - 输入验证不足：提供路径安全性验证，防止路径遍历攻击。

    Args:
        path: 要验证的路径
        base_dir: 基础目录（如果提供，确保路径在基础目录内）

    Returns:
        Tuple[bool, str]: (是否安全, 错误信息)
    """
    try:
        resolved_path = path.resolve()

        # 检查路径是否包含路径遍历攻击
        path_str = str(resolved_path)
        path_parts = path.parts

        # 检查路径部分是否包含路径遍历
        for part in path_parts:
            if part == ".." or part.startswith(".."):
                return False, "路径包含路径遍历攻击（..）"

        # 检查路径字符串中是否包含路径遍历模式
        if ".." in path_str or path_str.startswith(".."):
            return False, "路径包含路径遍历攻击（..）"

        # 如果提供了基础目录，确保路径在基础目录内
        if base_dir:
            base_resolved = base_dir.resolve()
            # 如果路径就是基础目录本身，也是允许的
            if resolved_path == base_resolved:
                pass  # 允许路径等于基础目录
            else:
                try:
                    resolved_path.relative_to(base_resolved)
                except ValueError:
                    return False, f"路径不在允许的基础目录内: {base_dir}"

        # 检查路径长度（Windows 路径长度限制约为 260 字符）
        if len(path_str) > 260:
            return False, f"路径过长（超过 260 字符）: {len(path_str)}"

        return True, ""
    except Exception as e:
        return False, f"路径验证失败: {str(e)}"


def validate_filename(filename: str) -> Tuple[bool, str]:
    """验证文件名安全性

    优化点 #19 - 输入验证不足：提供文件名安全性验证，防止特殊字符注入。

    Args:
        filename: 文件名（不包含路径）

    Returns:
        Tuple[bool, str]: (是否安全, 错误信息)
    """
    if not filename or not filename.strip():
        return False, "文件名不能为空"

    filename = filename.strip()

    # 检查路径分隔符
    if "/" in filename or "\\" in filename:
        return False, "文件名不能包含路径分隔符（/ 或 \\）"

    # 检查路径遍历
    if ".." in filename:
        return False, "文件名不能包含路径遍历（..）"

    # 检查 Windows 保留字符
    invalid_chars = ["<", ">", ":", '"', "|", "?", "*"]
    found_chars = [char for char in invalid_chars if char in filename]
    if found_chars:
        return False, f"文件名包含非法字符: {', '.join(found_chars)}"

    # 检查文件名长度
    if len(filename) > 255:
        return False, f"文件名过长（超过 255 字符）: {len(filename)}"

    # 检查 Windows 保留名称
    reserved_names = [
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "COM1",
        "COM2",
        "COM3",
        "COM4",
        "COM5",
        "COM6",
        "COM7",
        "COM8",
        "COM9",
        "LPT1",
        "LPT2",
        "LPT3",
        "LPT4",
        "LPT5",
        "LPT6",
        "LPT7",
        "LPT8",
        "LPT9",
    ]
    # 获取文件名（不含扩展名）并转换为大写
    name_without_ext = filename.split(".")[0].upper()
    if name_without_ext in reserved_names:
        return False, f"文件名不能是 Windows 保留名称: {name_without_ext}"

    return True, ""


def sanitize_filename(filename: str) -> str:
    """清理文件名，移除不安全字符

    优化点 #19 - 输入验证不足：自动清理文件名中的不安全字符。

    Args:
        filename: 原始文件名

    Returns:
        str: 清理后的文件名
    """
    if not filename:
        return "unnamed"

    # 移除路径分隔符
    filename = filename.replace("/", "_").replace("\\", "_")

    # 移除路径遍历
    filename = filename.replace("..", "_")

    # 移除 Windows 保留字符
    for char in ["<", ">", ":", '"', "|", "?", "*"]:
        filename = filename.replace(char, "_")

    # 移除控制字符
    filename = re.sub(r"[\x00-\x1f\x7f]", "_", filename)

    # 限制长度
    if len(filename) > 255:
        filename = filename[:255]

    # 如果清理后为空，使用默认名称
    if not filename.strip():
        filename = "unnamed"

    return filename.strip()


async def read_files_batch_async(
    files: List[Path],
    encoding: str,
    logger: logging.Logger,
    process_id: int,
) -> Dict[Path, str]:
    """使用 aiofiles 异步批量读取文件内容。

    读取失败的文件会在日志中记录 warning，并在结果中省略。
    """
    results: Dict[Path, str] = {}

    async def _read_one(path: Path) -> None:
        try:
            async with aiofiles.open(path, "r", encoding=encoding) as f:
                content = await f.read()
            results[path] = content
        except Exception as e:  # noqa: BLE001
            logger.warning("线程 %d: 读取文件失败: %s，错误: %s", process_id, path, e)

    await asyncio.gather(*[_read_one(p) for p in files])
    return results
