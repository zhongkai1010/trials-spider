"""百度百科机构名称解析 worker 单独运行入口."""

from .run import CnBaiduBaikeWorker


def main() -> None:
    CnBaiduBaikeWorker.main()


if __name__ == "__main__":
    main()
