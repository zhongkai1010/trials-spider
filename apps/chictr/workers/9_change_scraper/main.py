"""ChiCTR 历史版本列表解析 worker 单独运行入口."""

from .run import ChangeScraperWorker


def main() -> None:
    ChangeScraperWorker.main()


if __name__ == "__main__":
    main()
