"""Monorepo 路径解析（trials-spider 位于 trials/trials-spider/ 下）。"""

from __future__ import annotations

from pathlib import Path


def monorepo_root() -> Path:
    """返回 monorepo 根目录 ``trials/``。"""
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """返回 monorepo 共享数据目录 ``trials/data/``。"""
    return monorepo_root() / "data"


def logs_dir() -> Path:
    """返回本子模块日志目录 ``trials-spider/logs/``。"""
    return monorepo_root() / "trials-spider" / "logs"
