"""药用辅料登记 worker 单独运行入口。"""

from .run import MaterialCertificateWorker


def main() -> None:
    MaterialCertificateWorker.main()


if __name__ == "__main__":
    main()
