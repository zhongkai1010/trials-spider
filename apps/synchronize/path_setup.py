"""将仓库根目录与本应用目录加入 ``sys.path``。

便于在 ``apps/synchronize`` 下直接执行 ``python main.py`` 或
``python -m workers.<n>_syn_xxx.main`` 时解析 ``common`` 与 ``workers`` / ``utils``。
"""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_project_paths() -> None:
    """若尚未加入，则插入本应用目录与仓库根目录（顺序：应用优先）。"""
    app_root = Path(__file__).resolve().parent
    repo_root = app_root.parents[1]
    for p in (app_root, repo_root):
        s = str(p)
        if s not in sys.path:
            sys.path.insert(0, s)
