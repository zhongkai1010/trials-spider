"""CDE药品名称收集 worker 单独运行入口."""

from .run import CdeDrugWorker


def main() -> None:
    CdeDrugWorker.main()


if __name__ == "__main__":
    main()
