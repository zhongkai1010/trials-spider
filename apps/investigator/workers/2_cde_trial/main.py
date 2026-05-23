"""CDE 研究者信息清理与映射 worker 单独运行入口."""

from .run import CdeTrialWorker


def main() -> None:
    CdeTrialWorker.main()


if __name__ == "__main__":
    main()
