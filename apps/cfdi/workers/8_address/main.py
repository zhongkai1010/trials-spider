"""CFDI 地址解析 worker 单独运行入口."""

from .run import AddressWorker


def main() -> None:
    """主函数：执行地址解析任务的入口点."""
    AddressWorker.main()


if __name__ == "__main__":
    main()
