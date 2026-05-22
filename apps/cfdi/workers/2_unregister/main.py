"""CFDI 注销记录检测 worker 单独运行入口."""

from .run import UnregisterWorker


def main() -> None:
    UnregisterWorker.main()


if __name__ == "__main__":
    main()
