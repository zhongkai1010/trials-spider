"""文件公共处理工具模块

提供文件操作的通用函数，包括：
- 获取完整路径（绝对路径）
- 获取指定目录文件列表
- 获取指定文件内容
- 删除文件
- 移动文件
"""

import os
import shutil
from pathlib import Path
from typing import List, Optional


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
