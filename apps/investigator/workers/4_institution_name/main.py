"""机构名称规范化 worker 单独运行入口."""

from .run import InstitutionNameWorker


def main() -> None:
    """主函数：执行机构名称规范化任务的入口点。"""
    InstitutionNameWorker.main()


if __name__ == "__main__":
    main()
