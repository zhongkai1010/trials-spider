"""CN_PURE clean_name 后处理 worker 单独运行入口."""

from .run import CnPureCleansingWorker


def main() -> None:
    CnPureCleansingWorker.main()


if __name__ == "__main__":
    main()
