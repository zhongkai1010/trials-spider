"""CFDI 数据解析 worker 单独运行入口."""

from .run import ParserWorker


def main() -> None:
    """主函数：执行数据解析任务的入口点."""
    ParserWorker.main()


if __name__ == "__main__":
    main()
