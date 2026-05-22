"""ChiCTR 详情页下载 worker 单独运行入口."""

from .run import DownloadWorker


def main() -> None:
    DownloadWorker.main()


if __name__ == "__main__":
    main()
