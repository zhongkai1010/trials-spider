"""CTR 研究者信息清理与映射 worker 单独运行入口."""

from .run import CtrWorker


def main() -> None:
    """主函数：执行 CTR 研究者信息清理与映射任务的入口点。"""
    CtrWorker.main()


if __name__ == "__main__":
    main()
