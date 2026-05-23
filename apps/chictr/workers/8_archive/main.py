"""ChiCTR 文件归档 worker 单独运行入口."""

from .run import ArchiveWorker


def main() -> None:
    ArchiveWorker.main()


if __name__ == "__main__":
    main()
