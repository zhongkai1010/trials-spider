"""ChiCTR 机构信息解析 worker 单独运行入口."""

from .run import InstitutionWorker


def main() -> None:
    InstitutionWorker.main()


if __name__ == "__main__":
    main()
