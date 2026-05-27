"""分组聚合药品标准表 worker 单独运行入口."""

from .run import GroupMergeWorker


def main() -> None:
    GroupMergeWorker.main()


if __name__ == "__main__":
    main()
