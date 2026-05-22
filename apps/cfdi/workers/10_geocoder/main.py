"""CFDI 地理编码 worker 单独运行入口."""

from .run import GeocoderWorker


def main() -> None:
    GeocoderWorker.main()


if __name__ == "__main__":
    main()
