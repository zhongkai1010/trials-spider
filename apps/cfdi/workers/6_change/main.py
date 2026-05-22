"""CFDI 机构变更比较 worker 单独运行入口."""

from .run import ChangeWorker


def main() -> None:
    """主函数：执行机构变更比较任务的入口点."""
    ChangeWorker.main()


if __name__ == "__main__":
    main()
