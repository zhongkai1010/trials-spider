"""NMPA 直接审批公示 worker 单独运行入口。"""

from .run import ReviewDirectWorker


def main() -> None:
    ReviewDirectWorker.main()


if __name__ == "__main__":
    main()
