"""研究者数据同步 worker 单独运行入口。"""

from .run import SynInvestigatorWorker


def main() -> None:
    SynInvestigatorWorker.main()


if __name__ == "__main__":
    main()
