"""伦理委员会匹配机构 worker 单独运行入口."""

from .run import MatchInstitutionWorker


def main() -> None:
    MatchInstitutionWorker.main()


if __name__ == "__main__":
    main()
