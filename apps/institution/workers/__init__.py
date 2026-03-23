"""机构名称清理与映射 Workers 包

提供所有 workers 的统一导入接口。
目录已按执行顺序命名，通过此文件保持统一的导入路径。

执行顺序：
1. standard - 标准机构名称基础数据
2. cde - CDE数据机构名称清理与映射
3. ctr - CTR数据机构名称清理与映射
4. cn_eng_mixed_cleansing - 中英混合名称清洗
5. cn_pure_cleansing - 纯中文名称清洗
6. eng_pure_cleansing - 纯英文名称清洗
7. none_lang_cleansing - 无语言名称清洗
8. classify - 数据分类（按 category 分发到拆分表）
9. cn_match - 中文匹配
10. cn_baidu_baike - 百度百科机构名称解析
11. cn_similarity - 中文相似度匹配
12. cn_classification - 中文机构分类
13. cn_api - 中文机构 API
"""

import sys
from importlib import import_module
from pathlib import Path

# Worker 名称映射：别名 -> 目录名
_WORKER_MAP = {
    "standard": "1_standard",
    "cde": "2_cde",
    "ctr": "3_ctr",
    "cn_eng_mixed_cleansing": "4_cn_eng_mixed_cleansing",
    "cn_pure_cleansing": "5_cn_pure_cleansing",
    "eng_pure_cleansing": "6_eng_pure_cleansing",
    "none_lang_cleansing": "7_none_lang_cleansing",
    "classify": "8_classify",
    "cn_match": "9_cn_match",
    "cn_baidu_baike": "10_cn_baidu_baike",
    "cn_similarity": "11_cn_similarity",
    "cn_classification": "12_cn_classification",
    "cn_api": "13_cn_api",
}


def _import_worker(old_name: str, new_dir: str):
    """导入 worker 模块，支持新旧目录名，并注册到 sys.modules"""
    workers_dir = Path(__file__).parent

    # 检查新目录是否存在（已重命名）
    new_dir_path = workers_dir / new_dir
    old_dir_path = workers_dir / old_name

    if new_dir_path.exists():
        # 目录已重命名，从新目录导入
        try:
            new_module = import_module(f".{new_dir}", package="workers")
            # 将模块注册到 sys.modules，使用旧名称作为键，这样 from workers.cde import run 就能工作
            sys.modules[f"workers.{old_name}"] = new_module
            # 同时注册新名称，以防万一
            sys.modules[f"workers.{new_dir}"] = new_module
            return new_module, new_module.run
        except ImportError as e:
            raise ImportError(f"无法从新目录导入 worker: {old_name} ({new_dir}) - {e}") from e
    elif old_dir_path.exists():
        # 目录未重命名，从旧目录导入
        try:
            old_module = import_module(f".{old_name}", package="workers")
            return old_module, old_module.run
        except ImportError as e:
            raise ImportError(f"无法从旧目录导入 worker: {old_name} - {e}") from e
    else:
        raise ImportError(f"Worker 目录不存在: {old_name} 或 {new_dir}")


# 按执行顺序导入所有 workers
# 1. standard（标准机构名称基础数据）
standard, standard_run = _import_worker("standard", "1_standard")

# 2. cde（CDE数据机构名称清理与映射）
cde, cde_run = _import_worker("cde", "2_cde")

# 3. ctr（CTR数据机构名称清理与映射）
ctr, ctr_run = _import_worker("ctr", "3_ctr")

# 4. cn_eng_mixed_cleansing（中英混合名称清洗）
cn_eng_mixed_cleansing, cn_eng_mixed_cleansing_run = _import_worker(
    "cn_eng_mixed_cleansing", "4_cn_eng_mixed_cleansing"
)

# 5. cn_pure_cleansing（纯中文名称清洗）
cn_pure_cleansing, cn_pure_cleansing_run = _import_worker("cn_pure_cleansing", "5_cn_pure_cleansing")

# 6. eng_pure_cleansing（纯英文名称清洗）
eng_pure_cleansing, eng_pure_cleansing_run = _import_worker("eng_pure_cleansing", "6_eng_pure_cleansing")

# 7. none_lang_cleansing（无语言名称清洗）
none_lang_cleansing, none_lang_cleansing_run = _import_worker("none_lang_cleansing", "7_none_lang_cleansing")

# 8. classify（数据分类）
classify, classify_run = _import_worker("classify", "8_classify")

# 9. cn_match（中文匹配）
cn_match, cn_match_run = _import_worker("cn_match", "9_cn_match")

# 10. cn_baidu_baike（百度百科机构名称解析）
cn_baidu_baike, cn_baidu_baike_run = _import_worker("cn_baidu_baike", "10_cn_baidu_baike")

# 11. cn_similarity（中文相似度匹配）
cn_similarity, cn_similarity_run = _import_worker("cn_similarity", "11_cn_similarity")

# 12. cn_classification（中文机构分类）
cn_classification, cn_classification_run = _import_worker("cn_classification", "12_cn_classification")

# 13. cn_api（中文机构 API）
cn_api, cn_api_run = _import_worker("cn_api", "13_cn_api")


__all__ = [
    "standard",
    "cde",
    "ctr",
    "cn_match",
    "cn_eng_mixed_cleansing",
    "cn_pure_cleansing",
    "eng_pure_cleansing",
    "none_lang_cleansing",
    "classify",
    "cn_similarity",
    "cn_baidu_baike",
    "cn_classification",
    "cn_api",
    "standard_run",
    "cde_run",
    "ctr_run",
    "cn_eng_mixed_cleansing_run",
    "cn_pure_cleansing_run",
    "eng_pure_cleansing_run",
    "none_lang_cleansing_run",
    "classify_run",
    "cn_match_run",
    "cn_similarity_run",
    "cn_baidu_baike_run",
    "cn_classification_run",
    "cn_api_run",
]
