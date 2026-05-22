"""NMPA 沟通交流 worker 单独运行入口。"""

from .run import ConsultationWorker


def main() -> None:
    ConsultationWorker.main()


if __name__ == "__main__":
    main()
