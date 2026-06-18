"""CDE 试验归档 zip 打包辅助（优先 7-Zip，回退标准库 zipfile）。"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from common.log import Logger

LOG = logging.getLogger(__name__)

ZipCompression = Literal["stored", "fast", "deflated"]
ZipBackend = Literal["auto", "7z", "zipfile"]
ProgressCallback = Callable[[int], None]
PackErrorCallback = Callable[[Path, BaseException], None]

_WINDOWS_7Z_CANDIDATES = (
    Path(r"C:\Program Files\7-Zip\7z.exe"),
    Path(r"C:\Program Files (x86)\7-Zip\7z.exe"),
)

_7Z_MX: dict[ZipCompression, str] = {
    "stored": "0",
    "fast": "1",
    "deflated": "5",
}


def normalize_zip_compression(zip_compression: str) -> ZipCompression:
    """校验并规范化 ``zip_compression`` 配置值。"""
    mode = (zip_compression or "stored").strip().lower()
    if mode in {"stored", "fast", "deflated"}:
        return mode
    LOG.warning("未知 zip_compression=%s，回退为 stored", zip_compression)
    return "stored"


def normalize_zip_backend(zip_backend: str) -> ZipBackend:
    """校验并规范化 ``zip_backend`` 配置值。"""
    mode = (zip_backend or "auto").strip().lower()
    if mode in {"auto", "7z", "zipfile"}:
        return mode
    LOG.warning("未知 zip_backend=%s，回退为 auto", zip_backend)
    return "auto"


def find_7z_executable(configured_path: str) -> Path | None:
    """解析 7-Zip 可执行文件路径；``configured_path`` 为空时自动探测。"""
    configured = (configured_path or "").strip()
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return candidate.resolve()
        LOG.warning("配置的 seven_zip_path 不存在: %s", configured)
    path_7z = shutil.which("7z")
    if path_7z:
        return Path(path_7z).resolve()
    for candidate in _WINDOWS_7Z_CANDIDATES:
        if candidate.is_file():
            return candidate.resolve()
    return None


def effective_zip_backend(zip_backend: ZipBackend, seven_zip_exe: Path | None) -> ZipBackend:
    """计算实际会使用的打包后端（不抛异常）。"""
    if zip_backend == "zipfile":
        return "zipfile"
    if seven_zip_exe is not None:
        return "7z"
    return "zipfile"


def resolve_zip_backend(zip_backend: ZipBackend, seven_zip_exe: Path | None) -> ZipBackend:
    """解析打包后端；``zip_backend=7z`` 且找不到可执行文件时抛错。"""
    if zip_backend == "7z" and seven_zip_exe is None:
        raise FileNotFoundError("zip_backend=7z 但未找到 7-Zip 可执行文件（请安装 7-Zip 或配置 seven_zip_path）")
    effective = effective_zip_backend(zip_backend, seven_zip_exe)
    if zip_backend == "auto" and seven_zip_exe is None:
        LOG.warning("未找到 7-Zip，zip_backend=auto 回退 zipfile")
    return effective


def describe_zip_backend(zip_backend: ZipBackend, seven_zip_exe: Path | None) -> str:
    """生成日志用的后端描述。"""
    effective = effective_zip_backend(zip_backend, seven_zip_exe)
    if effective == "7z" and seven_zip_exe is not None:
        return f"7z ({seven_zip_exe})"
    return effective


def default_zip_threads(configured: int) -> int:
    """解析归档 zip 线程数配置。"""
    if configured > 0:
        return configured
    return max(1, (os.cpu_count() or 4))


def open_zipfile_for_write(zip_path: Path, zip_compression: ZipCompression) -> zipfile.ZipFile:
    """按配置打开标准库 ``ZipFile`` 写入句柄。"""
    if zip_compression == "stored":
        return zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED)
    if zip_compression == "fast":
        return zipfile.ZipFile(
            zip_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=1,
        )
    return zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED)


def pack_files_to_zip(
    zip_path: Path,
    file_paths: list[Path],
    *,
    zip_compression: ZipCompression = "stored",
    zip_backend: ZipBackend = "auto",
    seven_zip_path: str = "",
    zip_threads: int = 0,
    progress_cb: ProgressCallback | None = None,
    on_pack_error: PackErrorCallback | None = None,
) -> tuple[int, int, list[Path]]:
    """将多个文件写入 zip。

       ``zip_backend=auto`` 时优先 7-Zip，找不到可执行文件则回退 ``zipfile``。
    7z 要求所有源文件位于同一目录，且会打包该目录下全部文件（与步骤 6 列举一致）。
    """
    seven_zip_exe = find_7z_executable(seven_zip_path)
    backend = resolve_zip_backend(zip_backend, seven_zip_exe)
    threads = default_zip_threads(zip_threads)
    if backend == "7z" and seven_zip_exe is not None:
        return _pack_with_7z(
            zip_path,
            file_paths,
            zip_compression=zip_compression,
            seven_zip_exe=seven_zip_exe,
            zip_threads=threads,
            progress_cb=progress_cb,
            on_pack_error=on_pack_error,
        )
    return _pack_with_zipfile(
        zip_path,
        file_paths,
        zip_compression=zip_compression,
        progress_cb=progress_cb,
        on_pack_error=on_pack_error,
    )


def _pack_with_7z(
    zip_path: Path,
    file_paths: list[Path],
    *,
    zip_compression: ZipCompression,
    seven_zip_exe: Path,
    zip_threads: int,
    progress_cb: ProgressCallback | None,
    on_pack_error: PackErrorCallback | None,
) -> tuple[int, int, list[Path]]:
    if not file_paths:
        return 0, 0, []
    source_dir = file_paths[0].parent
    for file_path in file_paths:
        if file_path.parent != source_dir:
            raise ValueError("7-Zip 打包要求所有文件位于同一目录")

    zip_path = zip_path.resolve()
    if zip_path.exists():
        zip_path.unlink()

    cmd: list[str] = [
        str(seven_zip_exe),
        "a",
        "-tzip",
        f"-mx={_7Z_MX[zip_compression]}",
        f"-mmt={zip_threads}",
        str(zip_path),
        "*",
    ]
    try:
        completed = subprocess.run(
            cmd,
            cwd=source_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        if on_pack_error is not None:
            for file_path in file_paths:
                on_pack_error(file_path, exc)
        if zip_path.exists():
            zip_path.unlink(missing_ok=True)
        return 0, len(file_paths), []

    if completed.returncode >= 2:
        detail = (completed.stderr or completed.stdout or "").strip()
        LOG.error("7-Zip 打包失败 exit=%s: %s", completed.returncode, detail)
        if on_pack_error is not None:
            err = RuntimeError(f"7-Zip 退出码 {completed.returncode}: {detail}")
            for file_path in file_paths:
                on_pack_error(file_path, err)
        if zip_path.exists():
            zip_path.unlink(missing_ok=True)
        return 0, len(file_paths), []

    if completed.returncode == 1:
        LOG.warning("7-Zip 打包完成但有警告: %s", (completed.stderr or completed.stdout or "").strip())

    if progress_cb is not None:
        for _ in file_paths:
            progress_cb(1)
    return len(file_paths), 0, list(file_paths)


def _pack_with_zipfile(
    zip_path: Path,
    file_paths: list[Path],
    *,
    zip_compression: ZipCompression,
    progress_cb: ProgressCallback | None,
    on_pack_error: PackErrorCallback | None,
) -> tuple[int, int, list[Path]]:
    success_paths: list[Path] = []
    error_count = 0
    with open_zipfile_for_write(zip_path, zip_compression) as zf:
        for file_path in file_paths:
            try:
                zf.write(file_path, arcname=file_path.name)
                success_paths.append(file_path)
            except OSError as exc:
                error_count += 1
                if on_pack_error is not None:
                    on_pack_error(file_path, exc)
            if progress_cb is not None:
                progress_cb(1)
    return len(success_paths), error_count, success_paths


def remove_files_parallel(paths: list[Path], workers: int, logger: Logger) -> int:
    """并行删除已打包源文件。"""
    if not paths:
        return 0
    worker_count = max(1, workers)
    removed = 0
    failed = 0

    def _unlink_one(file_path: Path) -> bool:
        try:
            file_path.unlink()
            return True
        except OSError:
            return False

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        for ok in executor.map(_unlink_one, paths):
            if ok:
                removed += 1
            else:
                failed += 1
    if failed:
        logger.warning("  删除已打包文件失败 {} 个", failed)
    return removed
