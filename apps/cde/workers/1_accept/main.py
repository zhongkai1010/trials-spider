"""受理品种目录 worker 单独运行入口."""

from .run import AcceptWorker


def main() -> None:
    AcceptWorker.main()


if __name__ == "__main__":
    main()
