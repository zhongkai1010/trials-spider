"""生成 address.json worker 单独运行入口."""

from .run import GenerateWorker


def main() -> None:
    GenerateWorker.main()


if __name__ == "__main__":
    main()
