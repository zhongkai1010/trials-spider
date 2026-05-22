"""NMPA 突破性治疗 worker 单独运行入口。"""

from .run import BreakthroughWorker


def main() -> None:
    BreakthroughWorker.main()


if __name__ == "__main__":
    main()
