"""申办方名称去噪声 worker 单独运行入口."""

from .run import NameNoiseWorker


def main() -> None:
    NameNoiseWorker.main()


if __name__ == "__main__":
    main()
