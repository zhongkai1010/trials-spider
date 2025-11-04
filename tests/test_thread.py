import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from common.thread import calculate_thread_tasks, run_thread_pool_tasks


def test_calculate_thread_tasks():
    print("===== 开始: 线程区间计算测试 =====")
    r = calculate_thread_tasks(10, 2)
    print(f"分配(10,2)：{r}")
    assert r == [(1, 5), (6, 10)]
    r2 = calculate_thread_tasks(11, 3)
    print(f"分配(11,3)：{r2}")
    assert r2 == [(1, 4), (5, 8), (9, 11)]
    r3 = calculate_thread_tasks(8, 2, start_index=3)
    print(f"分配(8,2,3)：{r3}")
    assert r3 == [(3, 6), (7, 10)]
    print("===== 完成: 线程区间计算测试 =====")


def fake_task(start, end, tid):
    print(f"线程{tid}处理: {start}-{end}")
    # mock: 统计区间、线程ID作字符串
    return {"tid": tid, "sum": sum(range(start, end + 1))}


def test_run_thread_pool_tasks():
    print("===== 开始: 线程池并发调度测试 =====")
    tasks = [(1, 3, 1), (4, 5, 2)]
    res = run_thread_pool_tasks(tasks, fake_task, max_workers=2)
    print("聚合结果：", res)
    assert isinstance(res, list)
    ids = sorted([x["tid"] for x in res])
    assert ids == [1, 2]
    sums = sorted([x["sum"] for x in res])
    assert sums == [6, 9]  # 1+2+3=6, 4+5=9
    print("===== 完成: 线程池并发调度测试 =====")
