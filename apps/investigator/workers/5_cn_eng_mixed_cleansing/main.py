"""中英混合研究者名称清洗 worker 单独运行入口."""

from .run import CnEngMixedCleansingWorker


def main() -> None:
    """主函数：执行中英混合研究者名称清洗任务的入口点。"""
    CnEngMixedCleansingWorker.main()


if __name__ == "__main__":
    main()
