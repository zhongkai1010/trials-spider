"""ChiCTR 目标疾病信息解析 worker 单独运行入口."""

from .run import DiseaseWorker


def main() -> None:
    DiseaseWorker.main()


if __name__ == "__main__":
    main()
