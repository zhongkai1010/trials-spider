"""trials_company_name.name 词语频次 Top10 汇总（jieba + scikit-learn）.

从本地 SQLite 读取全部非空 name，先用 jieba 切分为完整词语，
再用 CountVectorizer 统计词语出现次数，输出频次最高的前 N 个词。

直接运行（需已安装依赖: ``pip install -e .``）:
    python tests/company/top10_company_names.py
"""

from __future__ import annotations

import sqlite3
import sys

import jieba
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer

DB_PATH = r"D:\projects\trials-spider\data\trials-spider.db"
TABLE_NAME = "trials_company_name"
COLUMN_NAME = "name"
TOP_K = 20


def _jieba_analyzer(text: str) -> list[str]:
    """将单条名称切分为词语列表（供 CountVectorizer 使用）."""
    return [word.strip() for word in jieba.lcut(text) if word.strip()]


def fetch_names() -> list[str]:
    """从 SQLite 读取全部非空 name（不做字数过滤）."""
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
    return [str(row[0]).strip() for row in rows]


def top_words_by_sklearn(names: list[str], *, top_k: int = TOP_K) -> list[tuple[str, int]]:
    """jieba 分词后用 CountVectorizer 统计词语频次，返回 Top-K.

    Args:
        names: 企业名称列表（每条视为一条文档）
        top_k: 返回前 K 个高频词

    Returns:
        (词语, 出现次数) 列表，按次数降序
    """
    if not names:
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
        count = int(freq[idx])
        if count <= 0:
            continue
        result.append((str(terms[idx]), count))
    return result


def main() -> None:
    print(f"数据库: {DB_PATH}")
    print(f"表: {TABLE_NAME}.{COLUMN_NAME}")
    print("统计方式: jieba 分词 + CountVectorizer 词语出现频次")
    print("-" * 60)

    names = fetch_names()
    print(f"读取记录数: {len(names)}")

    top_words = top_words_by_sklearn(names, top_k=TOP_K)
    if not top_words:
        print("无可用数据")
        sys.exit(1)

    print(f"\nTop {TOP_K} 高频词语:\n")
    for rank, (term, count) in enumerate(top_words, start=1):
        print(f"{rank:2d}. {count:>7}  {term!r}")


if __name__ == "__main__":
    main()
