"""CFDI 勘误 worker 单独运行入口."""

from .run import ErratumWorker


def main() -> None:
    """主函数：执行勘误任务的入口点."""
    ErratumWorker.main()


if __name__ == "__main__":
    main()
