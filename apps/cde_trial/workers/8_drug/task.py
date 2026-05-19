"""CDE 试验药物提取单任务逻辑

每个线程负责一段 ``cde_trials`` 已解析记录：读取 ``test_drug`` JSON，按项解析 ``name`` / ``usage``
拼接字段，平铺 upsert 至 ``cde_trials_drug``。
"""

import logging

from common.database import SQLiteClient
from common.str_utils import val
from common.tqdm import create_tqdm
from constants import APP_NAME
from database.cde_trials import fetch_parsed_cde_trials_drug_source_range
from database.cde_trials_drug import upsert_cde_trials_drug
from utils.config import DrugConfig
from utils.test_drug_parse import load_test_drug_items, parse_test_drug_name, parse_test_drug_usage


def task(
    start_index: int,
    end_index: int,
    process_id: int,
    drug_config: DrugConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
) -> int:
    """处理 ``[start_index, end_index]`` 内已解析试验行，展开 ``test_drug`` 并写入 ``cde_trials_drug``。

    Args:
        start_index: 起始下标（含），与 ``count_parsed_cde_trials`` + ``ORDER BY registration_number`` 对齐。
        end_index: 结束下标（含）。
        process_id: 线程编号，用于日志。
        drug_config: 药物提取配置（含数据库路径与批量提交条数）。
        logger: 日志对象。
        position: ``tqdm`` 纵向位置。

    Returns:
        本区间内成功执行的 ``upsert_cde_trials_drug`` 调用次数（展开后的行数之和）。
    """
    total = end_index - start_index + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{APP_NAME}-试验药[{start_index}-{end_index}]",
        unit="条",
        position=position,
    )
    rows_upserted = 0
    success_trials = 0
    error_trials = 0
    batch_size = max(1, drug_config.batch_size)
    trials_since_commit = 0
    db = SQLiteClient(drug_config.database_path, drug_config)

    try:
        # region 步骤1: 拉取区间数据
        offset = start_index
        limit = total
        rows = fetch_parsed_cde_trials_drug_source_range(db, offset, limit)
        # endregion

        # region 步骤2: 逐条解析并写入
        for r in rows:
            reg = val(r.get("registration_number"))
            if not reg:
                error_trials += 1
                pbar.update(1)
                continue
            try:
                drug_name = val(r.get("drug_name"))
                drug_type = val(r.get("drug_type"))
                indication = val(r.get("indication"))
                items = load_test_drug_items(r.get("test_drug"))
                for item in items:
                    name_parts = parse_test_drug_name(item.get("name"))
                    usage_parts = parse_test_drug_usage(item.get("usage"))
                    upsert_cde_trials_drug(
                        db,
                        registration_number=reg,
                        drug_name=drug_name,
                        drug_type=drug_type,
                        indication=indication,
                        generic_name_cn=name_parts["generic_name_cn"],
                        generic_name_en=name_parts["generic_name_en"],
                        product_name=name_parts["product_name"],
                        dosage_form=usage_parts["dosage_form"],
                        specification=usage_parts["specification"],
                        dosage_usage=usage_parts["dosage_usage"],
                        treatment_duration=usage_parts["treatment_duration"],
                        commit=False,
                    )
                    rows_upserted += 1
                success_trials += 1
                trials_since_commit += 1
                if trials_since_commit >= batch_size:
                    db.commit()
                    trials_since_commit = 0
            except Exception as e:
                error_trials += 1
                logger.error(
                    "  线程 %d: registration_number=%s 处理失败: %s",
                    process_id,
                    reg,
                    e,
                    exc_info=True,
                )
            pbar.set_postfix(注册号=reg[:20] if reg else "")
            pbar.update(1)
        # endregion

        if trials_since_commit > 0:
            db.commit()
        logger.info(
            "  线程 %d: 范围 [%d-%d] 完成，成功试验=%d，失败试验=%d，写入药物明细行=%d",
            process_id,
            start_index,
            end_index,
            success_trials,
            error_trials,
            rows_upserted,
        )
    finally:
        db.close()
        pbar.close()

    return rows_upserted
