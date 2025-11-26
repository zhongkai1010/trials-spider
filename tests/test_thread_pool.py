from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime
import time
import threading


def task(id, max=100, shutdown_event=None):
    print("[线程{}] 开启线程".format(id))
    count = 0

    while count < max:
        # 检查中断信号
        if shutdown_event and shutdown_event.is_set():
            print("[线程{}] 检测到 shutdown_event 已设置，正在退出循环".format(id))
            break

        now = datetime.now()
        print(
            "线程 {} - 第 {} 次 - 日期: {}".format(
                id, count + 1, now.strftime("%Y-%m-%d %H:%M:%S")
            )
        )
        count += 1

        # 分段睡眠，可以更快响应中断信号
        if shutdown_event:
            # 如果设置了中断事件，分段睡眠以便更快响应
            for _ in range(10):  # 将 1 秒分成 10 段，每段 0.1 秒
                if shutdown_event.is_set():
                    print("[线程{}] 在睡眠中检测到 shutdown_event，退出睡眠".format(id))
                    break
                time.sleep(0.1)
        else:
            time.sleep(1)

    print("[线程{}] 结束线程，共执行 {} 次".format(id, count))


def main():
    max_workers = 10
    max_count = 100  # 每个线程执行的最大次数

    # 创建共享的中断事件
    shutdown_event = threading.Event()

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 根据 max_workers 开启多个线程
            futures = []
            for i in range(1, max_workers + 1):
                future = executor.submit(
                    task, id=i, max=max_count, shutdown_event=shutdown_event
                )
                futures.append(future)

            # 等待所有线程完成，使用 wait 配合超时可以更快响应中断
            try:
                remaining_futures = set(futures)
                print(
                    "[日志] 开始等待所有线程完成，剩余线程数: {}".format(
                        len(remaining_futures)
                    )
                )
                while remaining_futures:
                    done, not_done = wait(
                        remaining_futures, timeout=0.1, return_when=FIRST_COMPLETED
                    )
                    for future in done:
                        try:
                            print(
                                "[日志] 等待线程完成，剩余: {}".format(
                                    len(remaining_futures)
                                )
                            )
                            future.result()
                            print(
                                "[日志] 线程已完成，剩余: {}".format(
                                    len(remaining_futures) - 1
                                )
                            )
                        except Exception as e:
                            print(
                                "[日志] 线程执行异常: {}, 剩余: {}".format(
                                    e, len(remaining_futures) - 1
                                )
                            )
                        remaining_futures.remove(future)
                print("[日志] 所有线程正常完成")
            except KeyboardInterrupt:
                # 收到 Ctrl+C，设置中断事件，通知所有线程退出
                print("\n[日志] ========== 收到中断信号（Ctrl+C）==========")
                print("[日志] 当前剩余线程数: {}".format(len(remaining_futures)))
                print("[日志] 步骤1: 设置 shutdown_event 通知所有线程退出")
                shutdown_event.set()
                print("[日志] shutdown_event 已设置")

                # 等待所有线程完成
                print("[日志] 步骤2: 等待所有线程完成（超时2秒）")
                done, not_done = wait(remaining_futures, timeout=2.0)
                print(
                    "[日志] 等待完成，已完成: {}, 未完成: {}".format(
                        len(done), len(not_done)
                    )
                )

                print("[日志] 步骤3: 检索所有 future 的结果和异常")
                for i, future in enumerate(remaining_futures, 1):
                    try:
                        print(
                            "[日志]   检索 future {}/{}".format(
                                i, len(remaining_futures)
                            )
                        )
                        future.result()
                        print("[日志]   future {} 完成".format(i))
                    except Exception as e:
                        print("[日志]   future {} 异常: {}".format(i, e))

                print("[日志] 步骤4: 所有线程已终止")
                print("[日志] ========================================")
                raise
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n程序被用户中断")
