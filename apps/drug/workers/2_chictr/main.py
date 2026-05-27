"""ChiCTR药品名称收集 worker 单独运行入口."""

from .run import ChictrDrugWorker


def main() -> None:
    ChictrDrugWorker.main()


if __name__ == "__main__":
    main()
