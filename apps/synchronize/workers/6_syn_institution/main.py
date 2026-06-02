"""机构数据同步 worker 单独运行入口。"""

from .run import SynInstitutionWorker


def main() -> None:
    SynInstitutionWorker.main()


if __name__ == "__main__":
    main()
