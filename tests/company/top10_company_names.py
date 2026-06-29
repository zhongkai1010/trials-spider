"""trials_company_event.name 词语频次 Top10 汇总（jieba + scikit-learn）.

从本地 SQLite 读取全部非空 name，先用 jieba 切分为完整词语，
再按 ``WORD_LEN`` 过滤字数（如 3 表示只统计 3 字词），用 CountVectorizer 统计出现次数。

直接运行（需已安装依赖: ``pip install -e .``）:
    python tests/company/top10_company_names.py
"""

from __future__ import annotations

import sqlite3
import sys

import jieba
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer

from common.paths import data_dir

DB_PATH = str(data_dir() / "trials-spider-company.db")
TABLE_NAME = "trials_company_event"
COLUMN_NAME = "name"
TOP_K = 20

# 只统计指定字数的词（按 Unicode 字符数）；设为 None 表示不限字数
WORD_LEN: int | None = 4


def main() -> None:
    """读取企业名称、统计高频词并打印 Top-K 列表。

    处理流程：
    1. 打印数据库与统计参数。
    2. 从 SQLite 读取 cn_pure 类别非空 name。
    3. 用 jieba + CountVectorizer 统计词语频次。
    4. 按次数降序输出 Top-K。
    """
    print(f"数据库: {DB_PATH}")
    print(f"表: {TABLE_NAME}.{COLUMN_NAME}")
    word_desc = f"仅 {WORD_LEN} 字词" if WORD_LEN is not None else "不限字数"
    print(f"统计方式: jieba 分词 + CountVectorizer 词语频次（{word_desc}）")
    print("-" * 60)

    names = fetch_names()
    print(f"读取记录数: {len(names)}")

    top_words = top_words_by_sklearn(names, top_k=TOP_K)
    if not top_words:  # 无可用分词结果
        print("无可用数据")
        sys.exit(1)

    print(f"\nTop {TOP_K} 高频词语（{word_desc}）:\n")
    for rank, (term, count) in enumerate(top_words, start=1):
        print(f"{rank:2d}. {count:>7}  {term!r}")


def fetch_names() -> list[str]:
    """从 SQLite 读取 cn_pure 类别全部非空 name。

    Args:
        无（使用模块级 ``DB_PATH`` / ``TABLE_NAME`` / ``COLUMN_NAME``）。

    Returns:
        去首尾空白后的企业名称列表。
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        rows = conn.execute(
            f"""
            SELECT {COLUMN_NAME}
            FROM {TABLE_NAME}
            WHERE {COLUMN_NAME} IS NOT NULL
              AND category = 'cn_pure'
              AND TRIM({COLUMN_NAME}) != ''
            """
        ).fetchall()
    finally:
        conn.close()

    return [(row[0] or "").strip() for row in rows]


def top_words_by_sklearn(names: list[str], *, top_k: int = TOP_K) -> list[tuple[str, int]]:
    """jieba 分词后用 CountVectorizer 统计词语频次，返回 Top-K。

    处理流程：
    1. 空列表直接返回。
    2. 以 jieba 分析器构建词频矩阵。
    3. 按列求和取 Top-K 索引并组装结果。

    Args:
        names: 企业名称列表（每条视为一条文档）。
        top_k: 返回前 K 个高频词。

    Returns:
        (词语, 出现次数) 列表，按次数降序。
    """
    if not names:  # 无输入文档
        return []

    vectorizer = CountVectorizer(
        analyzer=_jieba_analyzer,
        token_pattern=None,
        lowercase=False,
    )
    matrix = vectorizer.fit_transform(names)
    freq = np.asarray(matrix.sum(axis=0)).ravel()
    terms = vectorizer.get_feature_names_out()

    top_indices = freq.argsort()[-top_k:][::-1]
    result: list[tuple[str, int]] = []
    for idx in top_indices:
        count = freq[idx]
        if count <= 0:  # 跳过零频次
            continue
        result.append((terms[idx], count))
    return result


def _jieba_analyzer(text: str) -> list[str]:
    """将单条名称切分为词语列表，并按 ``WORD_LEN`` 过滤（供 CountVectorizer 使用）。

    Args:
        text: 单条企业名称文本。

    Returns:
        过滤后的词语列表。
    """
    words = [word.strip() for word in jieba.lcut(text) if word.strip()]
    if WORD_LEN is not None:  # 按指定字数过滤
        words = [word for word in words if len(word) == WORD_LEN]
    return words


if __name__ == "__main__":
    main()
