"""伦理委员会名称规范化 worker 单独运行入口."""

from .run import NormalizeNameWorker


def main() -> None:
    NormalizeNameWorker.main()


if __name__ == "__main__":
    main()
