"""ChiCTR 历史版本详情下载 worker 单独运行入口."""

from .run import ChangeDownloadWorker


def main() -> None:
    ChangeDownloadWorker.main()


if __name__ == "__main__":
    main()
