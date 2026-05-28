"""CDE临床试验申办方名称收集 worker 单独运行入口."""

from .run import CdeTrialCompanyWorker


def main() -> None:
    CdeTrialCompanyWorker.main()


if __name__ == "__main__":
    main()
