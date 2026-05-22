"""CFDI 省份补全 worker 单独运行入口."""

from .run import ProvinceWorker


def main() -> None:
    ProvinceWorker.main()


if __name__ == "__main__":
    main()
