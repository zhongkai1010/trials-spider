"""ChiCTR 试验状态检查 worker 单独运行入口."""

from .run import StatusCheckWorker


def main() -> None:
    StatusCheckWorker.main()


if __name__ == "__main__":
    main()
