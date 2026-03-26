"""
名称处理工具模块

提供机构名称的规范化、分类等非数据库操作功能。
"""

import queue
from typing import Any, Dict, Optional, Tuple


def _entry_key(name: str, raw_clean_name: str) -> Tuple[str, str]:
    return (name, raw_clean_name)


def _norm_str_or_none(value: object) -> Optional[str]:
    s = str(value or "").strip()
    return s or None


def _safe_int(value: object) -> int:
    """安全转 int；失败返回 0。"""
    try:
        if value is None:
            return 0
        s = str(value).strip()
        if not s:
            return 0
        return int(s)
    except Exception:
        try:
            s = str(value).strip()
            if not s:
                return 0
            return int(s)
        except Exception:
            return 0


def int_from_stats(stats: Dict[str, Any], key: str) -> int:
    """从 worker task 返回的字典中安全读取整型统计。

    Args:
        stats: task 返回的统计字典
        key: 统计字段名（如 processed/updated/skipped/error）

    Returns:
        对应字段的 int 值；无法转换时返回 0。
    """
    v = stats.get(key, 0)
    try:
        return int(v) if v is not None else 0
    except (TypeError, ValueError):
        return 0


def progress_updater(pbar: Any, progress_queue: Any, total_count: int) -> None:
    """
    进度更新线程函数，从队列中读取进度更新信号并更新进度条

    Args:
        pbar: tqdm 进度条对象
        progress_queue: 进度队列（Manager().Queue()）
        total_count: 总记录数
    """
    processed_count = 0
    while processed_count < total_count:
        try:
            # 从队列中获取进度更新信号（阻塞等待）
            signal = progress_queue.get(timeout=1)
            if signal is None:  # 结束信号
                break
            processed_count += signal
            pbar.update(signal)
        except queue.Empty:
            # 超时或暂时没有进度更新，继续等待
            continue
        except (AttributeError, OSError, ConnectionError, KeyError):
            # 队列引用失效或 Manager 已关闭，退出线程
            # 这些异常通常发生在 Manager 关闭后尝试访问队列时
            break
        except Exception:
            # 其他异常，继续等待（避免线程崩溃）
            continue


def build_standard_index_for_cn_match(
    standard_list: list[Dict[str, object]],
) -> Dict[str, Dict[str, object]]:
    """由 raw_clean_name 构建去重索引（同键保留首条），供线程只读查找。"""
    standard_index: Dict[str, Dict[str, object]] = {}
    for item in standard_list:
        raw = str(item.get("raw_clean_name") or "").strip()
        if not raw or raw in standard_index:
            continue
        standard_index[raw] = dict(item)
    return standard_index
