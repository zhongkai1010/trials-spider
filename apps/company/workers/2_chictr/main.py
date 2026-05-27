"""ChiCTR 申办方名称收集 worker 单独运行入口."""
from .run import ChictrCompanyWorker
def main() -> None:
    ChictrCompanyWorker.main()
if __name__ == "__main__":
    main()
