"""临时脚本：解析本地 HTML 文件并写入 cde_trial 表。

用法::

    python scripts/cde_trial/parse_all_html.py

配置直接写死在脚本中，无需外部配置文件。
"""

from __future__ import annotations

import sys
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from pathlib import Path

# 确保项目根目录在 sys.path 中
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from apps.cde_trial.utils.page import parse_from_html
from common.file import get_html_files, read_files_batch
from common.tqdm import create_tqdm
from database import get_session_local, init_db
from database.repositories.cde_trial import CDETrialRepository
from database.types import DatabaseConfig

# ============================================================================
# 配置（写死）
# ============================================================================
DB_PATH = str(_PROJECT_ROOT / "data" / "cde_trial.db")
HTML_DIR = r"D:\药物临床试验登记与信息公示平台\all"
FILE_ENCODING = "utf-8"
THREAD_COUNT = 10
DB_BATCH_SIZE = 100
FILE_BATCH_SIZE = 100


# ============================================================================
# 线程处理函数
# ============================================================================
def _process_range(
    file_list: list[Path],
    start_index: int,
    end_index: int,
    process_id: int,
    position: int,
) -> dict[str, int]:
    total_files = end_index - start_index + 1
    pbar = create_tqdm(
        total=total_files,
        desc=f"线程{process_id}[{start_index}-{end_index}]",
        unit="文件",
        position=position,
    )
    success_count = 0
    error_count = 0
    batch_buffer: list[dict] = []

    try:
        with get_session_local()() as session:
            repo = CDETrialRepository(session)
            current = start_index
            while current <= end_index and current < len(file_list):
                file_batch_end = min(current + FILE_BATCH_SIZE - 1, end_index, len(file_list) - 1)
                file_batch_paths = [file_list[i] for i in range(current, file_batch_end + 1)]
                read_result = read_files_batch(file_batch_paths, FILE_ENCODING, None, process_id)

                for file in file_batch_paths:
                    if file not in read_result:
                        error_count += 1
                        pbar.update(1)
                        continue
                    html_content = read_result[file]
                    try:
                        parsed_data = parse_from_html(html_content)
                        registration_number = (parsed_data.get("registration_number") or "").strip()
                        if not registration_number:
                            error_count += 1
                            print(f"  线程{process_id}: 文件 {file.name} 跳过，原因: 缺少登记号")
                            pbar.update(1)
                            continue
                        parsed_data["registration_number"] = registration_number
                        parsed_data["is_parsed"] = 1
                        batch_buffer.append(parsed_data)
                        success_count += 1
                        if len(batch_buffer) >= DB_BATCH_SIZE:
                            repo.upsert_batch(batch_buffer)
                            batch_buffer.clear()
                    except Exception:
                        error_count += 1
                        print(f"  线程{process_id}: 文件 {file.name} 解析或入库异常")
                    finally:
                        pbar.update(1)
                current = file_batch_end + 1
            if batch_buffer:
                repo.upsert_batch(batch_buffer)
    finally:
        pbar.close()

    return {"inserted": success_count, "skipped": 0, "error": error_count}


def _split_tasks(total_count: int, thread_count: int) -> list[tuple[int, int]]:
    """按总量与线程数划分任务区间（闭区间）。"""
    if total_count <= 0:
        return []
    tc = max(1, thread_count)
    if tc >= total_count:
        return [(i, i) for i in range(total_count)]
    base = total_count // tc
    left = total_count % tc
    result = []
    start = 0
    for i in range(tc):
        end = start + base - 1 + (1 if i < left else 0)
        result.append((start, end))
        start = end + 1
    return result


# ============================================================================
# 主流程
# ============================================================================
def main() -> int:
    html_dir = Path(HTML_DIR)
    if not html_dir.is_dir():
        print(f"错误: 目录不存在: {HTML_DIR}")
        return 1

    html_files = get_html_files(html_dir) or []
    total_count = len(html_files)
    if total_count == 0:
        print(f"目录 {HTML_DIR} 下无 HTML 文件")
        return 0

    print(f"待处理文件数: {total_count}")
    print(f"线程数: {THREAD_COUNT}")
    print(f"数据库路径: {DB_PATH}")

    db_cfg = DatabaseConfig(database_path=DB_PATH)
    init_db(db_cfg)

    file_list = sorted(html_files, key=lambda f: f.name)
    task_ranges = _split_tasks(total_count, THREAD_COUNT)
    print(f"任务区间数: {len(task_ranges)}")

    results: list[dict[str, int]] = []
    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        futures: dict[Future, int] = {}
        for idx, (start, end) in enumerate(task_ranges):
            future = executor.submit(
                _process_range,
                file_list,
                start,
                end,
                idx + 1,
                idx + 1,
            )
            futures[future] = idx

        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                print(f"  线程异常: {e}")
                results.append({"inserted": 0, "skipped": 0, "error": 0})

    total_inserted = sum(r["inserted"] for r in results)
    total_errors = sum(r["error"] for r in results)
    print(f"\n完成: 成功={total_inserted}, 失败={total_errors}, 总计={total_count}")
    if total_count > 0:
        print(f"成功率: {total_inserted / total_count * 100:.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())