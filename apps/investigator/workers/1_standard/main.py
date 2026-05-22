"""标准研究者信息基础数据 worker 单独运行入口."""

from .run import StandardWorker


def main() -> None:
    """主函数：执行标准研究者信息基础数据任务的入口点。"""
    StandardWorker.main()


if __name__ == "__main__":
    main()
