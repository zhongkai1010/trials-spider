"""中文研究者名称匹配 worker 单独运行入口."""

from .run import CnMatchWorker


def main() -> None:
    CnMatchWorker.main()


if __name__ == "__main__":
    main()
