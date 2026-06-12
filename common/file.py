"""文件公共处理工具模块

按功能分组：
- 路径解析
- 目录与文件列表
- 文件读写（同步）
- 文件操作（删除、移动、解析后处理）
- 路径与文件名安全
- 文件列表排序与校验
- 异步读写
"""

import asyncio
import json
import os
import re
import shutil
from pathlib import Path
from typing import Optional

import aiofiles

from common.log import Logger

# ---------------------------------------------------------------------------
# 路径解析
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# 目录与文件列表
# ---------------------------------------------------------------------------


def get_file_list(
    directory: str,
    pattern: Optional[str] = None,
    recursive: bool = False,
    only_files: bool = True,
) -> list[Path]:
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


def get_html_files(parser_path: Path) -> Optional[list[Path]]:
    """获取目录下全部 .html 文件（不递归）。"""
    try:
        if not parser_path.exists() or not parser_path.is_dir():
            return None
        return [f for f in parser_path.glob("*.html") if f.is_file()]
    except (FileNotFoundError, NotADirectoryError, OSError):
        return None


# ---------------------------------------------------------------------------
# 文件读写（同步）
# ---------------------------------------------------------------------------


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
        with open(file_path_obj, encoding=encoding) as f:
            return f.read()
    except UnicodeDecodeError as e:
        raise ValueError(f"文件编码错误（尝试使用 {encoding} 编码）: {e}")


def read_files_batch(
    files: list[Path],
    encoding: str,
    logger: Logger,
    process_id: int,
) -> dict[Path, str]:
    """同步批量读取文件内容，读取失败的文件会被省略。"""
    results: dict[Path, str] = {}
    for path in files:
        try:
            with open(path, encoding=encoding) as f:
                results[path] = f.read()
        except Exception as e:  # noqa: BLE001
            logger.warning("线程 {}: 读取文件失败: {}，错误: {}", process_id, path, e)
    return results


def read_status_value(
    status_file: Path,
    key: str,
    logger: Logger,
    desc: str,
) -> Optional[int]:
    """从 JSON 状态文件中读取指定键的整数值。

    Args:
        status_file: 状态文件路径。
        key: 要读取的键名。
        logger: 日志对象。
        desc: 字段描述（用于日志）。

    Returns:
        读取到的整数值，文件不存在或键缺失或出错时返回 None。
    """
    try:
        if not status_file.exists():
            logger.warning("  状态文件不存在: {}", status_file)
            return None

        with open(status_file, encoding="utf-8") as f:
            data = json.load(f)

        value = data.get(key)
        if value is not None:
            return int(value)

        logger.warning("  状态文件中缺少 {} 字段({})", desc, key)
        return None
    except (json.JSONDecodeError, ValueError, OSError) as e:
        logger.exception(
            "  读取状态文件失败: {}",
            e,
        )
        return None


def write_status_value(
    status_file: Path,
    key: str,
    value: int,
    logger: Logger,
    desc: str,
) -> bool:
    """向 JSON 状态文件写入指定键的整数值，保留其他键。

    Args:
        status_file: 状态文件路径。
        key: 要写入的键名。
        value: 要写入的整数值。
        logger: 日志对象。
        desc: 字段描述（用于日志）。

    Returns:
        是否写入成功。
    """
    try:
        status_file.parent.mkdir(parents=True, exist_ok=True)

        data: dict = {}
        if status_file.exists():
            try:
                with open(status_file, encoding="utf-8") as f:
                    data = json.load(f) or {}
                if not isinstance(data, dict):
                    data = {}
            except (json.JSONDecodeError, ValueError, OSError) as e:
                logger.warning("  读取现有状态文件失败，将重写文件: {}", e)
                data = {}

        data[key] = value

        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("  写入状态文件成功，{}: {}", desc, value)
        return True
    except (OSError, ValueError) as e:
        logger.exception(
            "  写入状态文件失败: {}",
            e,
        )
        return False


def read_status_list(
    status_file: Path,
    key: str,
    logger: Logger,
    desc: str,
) -> list[str]:
    """从 JSON 状态文件中读取指定键的字符串列表。

    Args:
        status_file: 状态文件路径。
        key: 要读取的键名。
        logger: 日志对象。
        desc: 字段描述（用于日志）。

    Returns:
        读取到的字符串列表，文件不存在或键缺失或出错时返回空列表。
    """
    try:
        if not status_file.exists():
            return []

        with open(status_file, encoding="utf-8") as f:
            data = json.load(f)

        value = data.get(key)
        if value is not None and isinstance(value, list):
            return [str(x) for x in value]

        return []
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("  读取状态文件 {} 失败: {}", desc, e)
        return []


def write_status_list(
    status_file: Path,
    key: str,
    value: list[str],
    logger: Logger,
    desc: str,
) -> bool:
    """向 JSON 状态文件写入指定键的字符串列表，保留其他键。

    Args:
        status_file: 状态文件路径。
        key: 要写入的键名。
        value: 要写入的字符串列表（写入前会排序）。
        logger: 日志对象。
        desc: 字段描述（用于日志）。

    Returns:
        是否写入成功。
    """
    try:
        status_file.parent.mkdir(parents=True, exist_ok=True)

        data: dict = {}
        if status_file.exists():
            try:
                with open(status_file, encoding="utf-8") as f:
                    data = json.load(f) or {}
                if not isinstance(data, dict):
                    data = {}
            except (json.JSONDecodeError, ValueError, OSError) as e:
                logger.warning("  读取现有状态文件失败，将重写文件: {}", e)
                data = {}

        data[key] = sorted(value) if isinstance(value, list) else []

        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("  写入状态文件成功，{}: {} 项", desc, len(data[key]))
        return True
    except (OSError, ValueError) as e:
        logger.exception(
            "  写入状态文件失败: {}",
            e,
        )
        return False


def read_status_pairs(
    status_file: Path,
    key: str,
    logger: Logger,
    desc: str,
) -> set[tuple[str, str]]:
    """从 JSON 状态文件中读取指定键的 (str, str) 对集合（如 pairs: [[a,b], ...]）。

    Args:
        status_file: 状态文件路径。
        key: 要读取的键名。
        logger: 日志对象。
        desc: 字段描述（用于日志）。

    Returns:
        读取到的 (str, str) 对集合，文件不存在或键缺失或出错时返回空集合。
    """
    try:
        if not status_file.exists():
            return set()

        with open(status_file, encoding="utf-8") as f:
            data = json.load(f)

        value = data.get(key)
        if value is not None and isinstance(value, list):
            out: set[tuple[str, str]] = set()
            for item in value:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    out.add((str(item[0]), str(item[1])))
            return out

        return set()
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("  读取状态文件 {} 失败: {}", desc, e)
        return set()


def write_status_pairs(
    status_file: Path,
    key: str,
    value: set[tuple[str, str]],
    logger: Logger,
    desc: str,
) -> bool:
    """向 JSON 状态文件写入指定键的 (str, str) 对列表，保留其他键。

    Args:
        status_file: 状态文件路径。
        key: 要写入的键名。
        value: 要写入的 (str, str) 对集合（写入前会排序）。
        logger: 日志对象。
        desc: 字段描述（用于日志）。

    Returns:
        是否写入成功。
    """
    try:
        status_file.parent.mkdir(parents=True, exist_ok=True)

        data: dict = {}
        if status_file.exists():
            try:
                with open(status_file, encoding="utf-8") as f:
                    data = json.load(f) or {}
                if not isinstance(data, dict):
                    data = {}
            except (json.JSONDecodeError, ValueError, OSError) as e:
                logger.warning("  读取现有状态文件失败，将重写文件: {}", e)
                data = {}

        data[key] = [list(p) for p in sorted(value)]

        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("  写入状态文件成功，{}: {} 对", desc, len(data[key]))
        return True
    except (OSError, ValueError) as e:
        logger.exception(
            "  写入状态文件失败: {}",
            e,
        )
        return False


def append_status_pair_to_list_key(
    status_file: Path,
    key: str,
    pair: tuple[str, str],
    logger: Logger,
    desc: str,
) -> bool:
    """向 JSON 状态文件指定键下的 [[a,b],...] 列表追加一对；已存在则不变，其它键保留。

    Args:
        status_file: 状态文件路径。
        key: 键名（如 compare）。
        pair: (a, b)，写入前会 strip。
        logger: 日志对象。
        desc: 日志用字段描述。

    Returns:
        是否写入成功（已存在跳过仍返回 True）。
    """
    a = str(pair[0]).strip()
    b = str(pair[1]).strip()
    try:
        status_file.parent.mkdir(parents=True, exist_ok=True)
        data: dict = {}
        if status_file.exists():
            try:
                with open(status_file, encoding="utf-8") as f:
                    data = json.load(f) or {}
                if not isinstance(data, dict):
                    data = {}
            except (json.JSONDecodeError, ValueError, OSError) as e:
                logger.warning("  读取现有状态文件失败，将仅保留可解析字段后追加: {}", e)
                data = {}

        raw = data.get(key)
        lst: list = []
        if isinstance(raw, list):
            lst = list(raw)
        elif raw is not None:
            logger.warning("  状态键 {} 非列表，将重置为该键下的列表后再追加", key)
            lst = []

        existing: set[tuple[str, str]] = set()
        normalized: list[list[str]] = []
        for item in lst:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                pa = str(item[0]).strip()
                pb = str(item[1]).strip()
                t = (pa, pb)
                if t in existing:
                    continue
                existing.add(t)
                normalized.append([pa, pb])

        t_new = (a, b)
        if t_new not in existing:
            normalized.append([a, b])
            logger.info("  状态已追加 {}: [{}, {}]", desc, a, b)
        else:
            logger.info("  状态已含该对 {}，跳过写入: [{}, {}]", desc, a, b)

        data[key] = normalized
        with open(status_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except (OSError, ValueError, TypeError) as e:
        logger.exception(
            "  追加状态对失败: {}",
            e,
        )
        return False


# ---------------------------------------------------------------------------
# 文件操作（删除、移动、解析后处理）
# ---------------------------------------------------------------------------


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


def handle_file_after_parsing(
    file: Path,
    delete_source_file: bool,
    save_dir: Optional[str] = None,
    logger: Optional[Logger] = None,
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
                    logger.warning("保存文件失败: {} -> {}, 错误: {}", file, save_dir, e)
        if delete_source_file:
            try:
                os.remove(file)
            except Exception as e:
                if logger:
                    logger.warning("删除文件失败: {}, 错误: {}", file, e)
    except Exception as e:
        if logger:
            logger.warning("处理文件失败: {}, 错误: {}", file, e)


# ---------------------------------------------------------------------------
# 路径与文件名安全
# ---------------------------------------------------------------------------


def validate_path_safety(path: Path, base_dir: Optional[Path] = None) -> tuple[bool, str]:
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


def validate_filename(filename: str) -> tuple[bool, str]:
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


# ---------------------------------------------------------------------------
# 文件列表排序与校验
# ---------------------------------------------------------------------------


def sort_file_list(
    file_list: list[Path],
    sort_by: str = "name",
    sort_order: str = "asc",
) -> list[Path]:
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
    file_list: Optional[list[Path]],
    logger: Logger,
    sort_by: str = "name",
    sort_order: str = "asc",
) -> Optional[list[Path]]:
    """排序并校验文件列表；空或 None 返回 None。"""
    if file_list is None:
        return None
    if sort_by and sort_by != "none":
        file_list = sort_file_list(file_list, sort_by, sort_order)
        logger.info(
            "文件排序: sort_by={}, sort_order={}, 数量={}",
            sort_by,
            sort_order,
            len(file_list),
        )
    if len(file_list) == 0:
        logger.info("没有文件需要处理")
        return None
    return file_list


# ---------------------------------------------------------------------------
# 异步读写
# ---------------------------------------------------------------------------


async def read_files_batch_async(
    files: list[Path],
    encoding: str,
    logger: Logger,
    process_id: int,
) -> dict[Path, str]:
    """使用 aiofiles 异步批量读取文件内容。

    读取失败的文件会在日志中记录 warning，并在结果中省略。
    """
    results: dict[Path, str] = {}

    async def _read_one(path: Path) -> None:
        try:
            async with aiofiles.open(path, encoding=encoding) as f:
                content = await f.read()
            results[path] = content
        except Exception as e:  # noqa: BLE001
            logger.warning("线程 {}: 读取文件失败: {}，错误: {}", process_id, path, e)

    await asyncio.gather(*[_read_one(p) for p in files])
    return results


async def flush_file_buffer(
    buffer: list[tuple[str, str]],
    save_dir: Path,
    logger: Logger,
    range_id: str,
) -> None:
    """使用 aiofiles 将缓冲中的文件批量写入磁盘。

    Args:
        buffer: 列表，元素为 (filename, html_content)
        save_dir: 保存目录
        logger: 日志对象
        range_id: 任务范围标识（用于日志）
    """
    if not buffer:
        return

    save_dir.mkdir(parents=True, exist_ok=True)

    async def _write_one(name: str, content: str) -> None:
        filepath = save_dir / name
        try:
            async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
                await f.write(content)
        except Exception as e:  # noqa: BLE001
            logger.error(
                "任务 {}: 写入文件失败: {}，错误: {}",
                range_id,
                filepath,
                e,
            )

    await asyncio.gather(*[_write_one(name, html) for name, html in buffer])
