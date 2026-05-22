"""中文机构 API worker 单独运行入口."""

from .run import CnApiWorker


def main() -> None:
    CnApiWorker.main()


if __name__ == "__main__":
    main()
