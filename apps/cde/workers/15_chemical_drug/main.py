"""中国上市化学药品目录 worker 单独运行入口。"""

from .run import ChemicalDrugWorker


def main() -> None:
    ChemicalDrugWorker.main()


if __name__ == "__main__":
    main()
