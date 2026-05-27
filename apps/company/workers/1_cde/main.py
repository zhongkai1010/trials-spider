"""CDE公司名称收集 worker 单独运行入口."""

from .run import CdeCompanyWorker


def main() -> None:
    CdeCompanyWorker.main()


if __name__ == "__main__":
    main()
