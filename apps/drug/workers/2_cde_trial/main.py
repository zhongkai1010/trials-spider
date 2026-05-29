"""CDE临床试验药品名称收集 worker 单独运行入口."""

from .run import CdeTrialDrugWorker


def main() -> None:
    CdeTrialDrugWorker.main()


if __name__ == "__main__":
    main()
