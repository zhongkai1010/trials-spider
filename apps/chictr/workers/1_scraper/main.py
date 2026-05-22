"""ChiCTR 列表抓取 worker 单独运行入口."""

from .run import ScraperWorker


def main() -> None:
    ScraperWorker.main()


if __name__ == "__main__":
    main()
