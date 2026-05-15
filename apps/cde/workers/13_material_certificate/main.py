"""NMPA 药用辅料登记 worker 单独运行入口。

配置节 ``[material_certificate]``，物理目录 ``13_material_certificate``。
"""

from pathlib import Path

from common.worker import worker_main

from .run import run


def main() -> None:
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    worker_main(section="material_certificate", config_path=config_path, run_func=run)


if __name__ == "__main__":
    main()
