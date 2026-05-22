"""国家/区划代码 worker 单独运行入口."""

from .run import CountryCodeWorker


def main() -> None:
    CountryCodeWorker.main()


if __name__ == "__main__":
    main()
