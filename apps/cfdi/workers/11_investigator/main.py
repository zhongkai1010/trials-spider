"""CFDI 研究者数据同步 worker 单独运行入口."""

from .run import InvestigatorWorker


def main() -> None:
    InvestigatorWorker.main()


if __name__ == "__main__":
    main()
