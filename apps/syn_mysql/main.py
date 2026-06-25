"""
数据同步至 Web

执行流程：依次执行各 sync worker。
1. syn_region - 区域数据
2. syn_cfdi - CFDI
3. syn_cde - CDE 受理
4. syn_cde_trial - CDE 临床试验
5. syn_chictr - ChiCTR
6. syn_institution - 机构数据
7. syn_investigator - 研究者数据
8. syn_ethic - 伦理委员会数据
9. syn_company - 企业标准数据
10. syn_drug - 药品标准数据

使用方式：在 apps/syn_mysql 目录下执行 python main.py
"""

import sys
from pathlib import Path

from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import setup_app_logger
from constants import APP_NAME
from workers import (
    SynCDETrialWorker,  # pyrefly: ignore
    SynCDEWorker,  # pyrefly: ignore
    SynCFDIWorker,  # pyrefly: ignore
    SynChictrWorker,  # pyrefly: ignore
    SynCompanyWorker,  # pyrefly: ignore
    SynDrugWorker,  # pyrefly: ignore
    SynEthicWorker,  # pyrefly: ignore
    SynInstitutionWorker,  # pyrefly: ignore
    SynInvestigatorWorker,  # pyrefly: ignore
    SynRegionWorker,  # pyrefly: ignore
)


def main() -> None:
    """主函数：程序入口，依次执行各 sync worker。"""
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback=APP_NAME)
    logger = setup_app_logger(config)

    logger.info("=" * 60)
    logger.info("{} 任务开始执行", app_name)
    logger.info("=" * 60)

    workers = [
        (SynRegionWorker, "syn_region"),
        (SynCFDIWorker, "syn_cfdi"),
        (SynCDEWorker, "syn_cde"),
        (SynCDETrialWorker, "syn_cde_trial"),
        (SynChictrWorker, "syn_chictr"),
        (SynInstitutionWorker, "syn_institution"),
        (SynInvestigatorWorker, "syn_investigator"),
        (SynEthicWorker, "syn_ethic"),
        (SynCompanyWorker, "syn_company"),
        (SynDrugWorker, "syn_drug"),
    ]

    for worker_cls, section in workers:
        enabled = config.getboolean(section, "enabled", fallback=True)
        name = config.get(section, "name", fallback=section).strip() or section
        logger.info("-" * 60)
        logger.info("[{}] 开始", name)
        logger.info("-" * 60)
        if enabled:
            worker = worker_cls(config, logger)
            worker.run(config_path)
        else:
            logger.info("[{}] 任务已禁用", name)
        logger.info("")

    logger.info("=" * 60)
    logger.info("{} 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        sys.exit(1)
