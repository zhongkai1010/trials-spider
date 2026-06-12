"""CDE 试验 status.json 与滚动更新相关的辅助函数。"""

from __future__ import annotations


def compute_total_items_delta(cached_total_items: int | None, total_items: int) -> int:
    """总记录数相对 status 缓存的增加量（列表头部新增条数）。"""
    if cached_total_items is None or total_items <= cached_total_items:
        return 0
    return total_items - cached_total_items


def resolve_gotopage_offset(
    total_items_delta: int,
    last_updated_count: int,
    max_quantity: int,
) -> int:
    """滚动 HTML 续拉时传给 gotopage 的偏移量。

    头部最新由 scraper 写入库，update 只续拉尾部；中途续跑且总量增加时加 delta。
    ``last_updated_count=0`` 时从 1 重新分批，不加偏移。
    """
    if max_quantity == -1 or total_items_delta <= 0 or last_updated_count <= 0:
        return 0
    return total_items_delta
