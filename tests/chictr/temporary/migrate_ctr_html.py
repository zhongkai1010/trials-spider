"""临时脚本：多线程处理源目录 html，解析得到 last_refreshed_date 与 registration_number，
重命名为 2026_01_06_ChiCTR2600116840.html 格式并迁移到目标目录。
"""

import shutil
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Tuple

# 保证可导入 apps.chictr（临时脚本，先改 path 再导入）
_ROOT = Path(__file__).resolve().parents[3]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from apps.chictr.utils.parser_details import parse_from_html  # noqa: E402
from common.tqdm import create_tqdm  # noqa: E402

# 源目录、目标目录（可按需修改）
SOURCE_DIR = Path(r"D:\中国临床试验注册中心")
TARGET_DIR = Path(r"D:\projects\trials-spider\data\ctr")
THREAD_COUNT = 20
ENCODING = "utf-8"
# True=移动(删除源文件)，False=复制(保留源文件)
USE_MOVE = False


def _build_new_filename(last_refreshed_date: str | None, registration_number: str) -> str:
    """拼接新文件名：YYYY_MM_DD_ChiCTRxxx.html。"""
    date_part = (last_refreshed_date or "0000-00-00").replace("-", "_")
    reg = (registration_number or "").strip() or "unknown"
    return f"{date_part}_{reg}.html"


def _process_one(file_path: Path, target_dir: Path) -> Tuple[bool, str, str]:
    """处理单个文件：解析、生成新文件名、复制到目标目录。返回 (成功, 原路径, 新路径或错误信息)。"""
    try:
        content = file_path.read_text(encoding=ENCODING)
    except Exception as e:
        return False, str(file_path), f"读取失败: {e}"
    try:
        data = parse_from_html(content)
    except Exception as e:
        return False, str(file_path), f"解析失败: {e}"
    last_refreshed_date = data.get("last_refreshed_date")
    registration_number = data.get("registration_number") or ""
    new_name = _build_new_filename(last_refreshed_date, registration_number)
    target_path = target_dir / new_name
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        if USE_MOVE:
            shutil.move(str(file_path), str(target_path))
        else:
            shutil.copy2(file_path, target_path)
        return True, str(file_path), str(target_path)
    except Exception as e:
        return False, str(file_path), f"迁移失败: {e}"


def _task(
    thread_id: int,
    file_paths: List[Path],
    target_dir: Path,
) -> Tuple[int, int, List[str]]:
    """线程任务：处理一批文件，返回 (成功数, 失败数, 错误信息列表)。"""
    ok, err, errors = 0, 0, []
    total = len(file_paths)
    pbar = create_tqdm(
        total=total,
        desc=f"迁移[{thread_id}]",
        unit="文件",
        position=thread_id - 1,
    )
    try:
        for fp in file_paths:
            success, src, msg = _process_one(fp, target_dir)
            if success:
                ok += 1
                pbar.set_postfix(regno=(fp.stem[:20] if fp.stem else ""))
            else:
                err += 1
                errors.append(f"{src}: {msg}")
            pbar.update(1)
        return ok, err, errors
    finally:
        pbar.close()


def main() -> None:
    # 支持命令行指定：第1参数=源目录，第2参数=目标目录（可选）
    source_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else SOURCE_DIR
    target_dir = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else TARGET_DIR

    if not source_dir.exists() or not source_dir.is_dir():
        print(f"源目录不存在或不是目录: {source_dir}")
        print("用法: python migrate_ctr_html.py <源目录> [目标目录]")
        print("示例: python migrate_ctr_html.py D:\\中国临床试验注册中心目录 D:\\projects\\trials-spider\\data\\ctr")
        return
    files = sorted(source_dir.glob("*.html"), key=lambda p: p.name)
    if not files:
        print(f"源目录下无 .html 文件: {source_dir}")
        return
    print(f"源目录: {source_dir}")
    print(f"目标目录: {target_dir}")
    print(f"文件总数: {len(files)}")
    print(f"线程数: {THREAD_COUNT}")
    target_dir.mkdir(parents=True, exist_ok=True)

    # 按线程数划分任务范围
    n = len(files)
    workers = min(THREAD_COUNT, n)
    chunk = (n + workers - 1) // workers
    ranges = [files[i * chunk : (i + 1) * chunk] for i in range(workers)]

    total_ok, total_err = 0, 0
    all_errors: List[str] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_task, i + 1, chunk_files, target_dir): i for i, chunk_files in enumerate(ranges)}
        for fut in as_completed(futures):
            ok, err, errors = fut.result()
            total_ok += ok
            total_err += err
            all_errors.extend(errors)

    print(f"完成: 成功 {total_ok}, 失败 {total_err}")
    for msg in all_errors[:20]:
        print(f"  - {msg}")
    if len(all_errors) > 20:
        print(f"  ... 共 {len(all_errors)} 条错误")


if __name__ == "__main__":
    main()
