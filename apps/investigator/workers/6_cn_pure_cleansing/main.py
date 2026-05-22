"""纯中文研究者名称清洗 worker 单独运行入口."""

from .run import CnPureCleansingWorker


def main() -> None:
    CnPureCleansingWorker.main()


if __name__ == "__main__":
    main()
