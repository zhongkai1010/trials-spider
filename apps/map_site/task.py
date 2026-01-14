"""
站点名称映射任务处理模块

提供进程级别的数据处理逻辑，包括数据分类、数据库插入等功能。
"""

import logging
from dataclasses import dataclass
from queue import Queue
from typing import Dict, List

from common.sqlite import DatabaseConfig, SQLiteClient

from utils.database import _insert_name_to_table
from utils.utils import classify_name, normalize_name


def should_insert_record(source: str, clean_name: str, category: str) -> bool:
    """判断是否应该插入记录

    根据 source、clean_name 和 category 过滤数据，决定是否写入数据库。

    Args:
        source: 数据来源（如 "cfdi_institutions", "ctr_trials_details", "cde_trials"）
        clean_name: 规范化后的名称
        category: 名称分类（"eng_pure", "cn_pure", "cn_eng_mixed", "none_lang"）

    Returns:
        bool: True 表示应该插入，False 表示应该跳过
    """
    # 过滤掉 clean_name 为 "无" 的记录
    if clean_name == "无":
        return False

    # 如果 category 是 cn_pure，检查 clean_name 的最后两个字符是否为"公司"
    if category == "cn_pure":
        if clean_name and len(clean_name) >= 2:
            last_two_chars = clean_name[-2:]
            if last_two_chars == "公司":
                return False  # 过滤掉以"公司"结尾的记录

    return True


@dataclass(frozen=True)
class ProcessOptions:
    """处理选项数据类"""

    database_path: str
    use_wal_mode: bool


def process_records_range(
    name_records: List[Dict[str, str]],
    start_index: int,
    end_index: int,
    process_id: int,
    options: ProcessOptions,
    progress_queue: Queue[int | None],
) -> Dict[str, int]:
    """处理指定范围内的记录

    Args:
        name_records: 机构名称记录列表，每个元素包含 name, source, third_party_id
        start_index: 起始索引（包含）
        end_index: 结束索引（包含）
        process_id: 进程ID
        options: 处理选项
        progress_queue: 进度队列，用于发送进度更新信号

    Returns:
        Dict[str, int]: 各分类表的插入统计
            {
                'eng_pure': 数量,
                'cn_pure': 数量,
                'traditional': 数量,
                'cn_eng_mixed': 数量,
                'none_lang': 数量,
                'skipped': 跳过的数量
            }
    """
    logger = logging.getLogger(__name__)

    # 在子进程内创建数据库连接
    db_config = DatabaseConfig(
        use_wal_mode=options.use_wal_mode,
        create_if_not_exists=False,
    )
    db = SQLiteClient(options.database_path, db_config)

    # 表名映射
    table_map = {
        "eng_pure": "map_site_name_eng_pure",
        "cn_pure": "map_site_name_cn_pure",
        "traditional": "map_site_name_traditional",
        "cn_eng_mixed": "map_site_name_cn_eng_mixed",
        "none_lang": "map_site_name_none_lang",
    }

    stats = {
        "eng_pure": 0,
        "cn_pure": 0,
        "traditional": 0,
        "cn_eng_mixed": 0,
        "none_lang": 0,
        "skipped": 0,
    }

    try:
        # 处理指定范围内的记录
        for i in range(start_index, end_index + 1):
            if i >= len(name_records):
                break

            record = name_records[i]
            name = record["name"]
            source = record["source"]
            third_party_id = record["third_party_id"]
            country = record.get("country")
            province = record.get("province")
            city = record.get("city")
            district = record.get("district")

            # 分类
            category = classify_name(name)
            table_name = table_map[category]

            # 规范化名称（用于clean_name字段）
            clean_name = normalize_name(name)

            # 根据 source、clean_name 和 category 过滤数据
            if not should_insert_record(source, clean_name, category):
                # 被过滤掉，跳过插入
                stats["skipped"] += 1
                # 仍然发送进度更新信号（表示已处理）
                try:
                    progress_queue.put(1, block=False)
                except Exception:
                    pass
                continue

            # 插入记录（如果已存在会跳过）
            try:
                if _insert_name_to_table(
                    db,
                    table_name,
                    name,
                    clean_name,
                    source,
                    third_party_id,
                    country,
                    province,
                    city,
                    district,
                ):
                    stats[category] += 1
                    # 发送进度更新信号
                    try:
                        progress_queue.put(1, block=False)
                    except Exception:
                        pass  # 队列满时忽略
                else:
                    # 记录已存在，跳过
                    stats["skipped"] += 1
                    # 仍然发送进度更新信号（表示已处理）
                    try:
                        progress_queue.put(1, block=False)
                    except Exception:
                        pass
            except Exception as e:
                logger.error(
                    f"进程 {process_id} 处理记录失败: name={name}, error={e}",
                    exc_info=True,
                )
                # 即使失败也更新进度
                try:
                    progress_queue.put(1, block=False)
                except Exception:
                    pass

    except Exception as e:
        logger.error(f"进程 {process_id} 执行异常: {e}", exc_info=True)
    finally:
        db.close()

    return stats
