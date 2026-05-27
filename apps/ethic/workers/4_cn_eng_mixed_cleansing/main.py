"""中英混合伦理委员会名称清洗 worker 单独运行入口."""

from .run import CnEngMixedCleansingWorker


def main() -> None:
    CnEngMixedCleansingWorker.main()


if __name__ == "__main__":
    main()
