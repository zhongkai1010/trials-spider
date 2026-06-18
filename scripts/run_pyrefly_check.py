"""一次性运行 trials-spider 全项目 Pyrefly 类型检查。

底层命令为 ``pyrefly check``（项目模式，读取 ``pyproject.toml`` 的 ``[tool.pyrefly]``）。
也可传入具体文件/目录，切换为单文件检查模式。

依赖安装::

    pip install pyrefly

示例::

    python scripts/run_pyrefly_check.py
    python scripts/run_pyrefly_check.py --report reports/pyrefly.txt
    python scripts/run_pyrefly_check.py --summarize
    python scripts/run_pyrefly_check.py -- apps/ethic/workers/3_normalize_name/run.py
    python scripts/run_pyrefly_check.py -- --count-errors=0
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "pyproject.toml"
DEFAULT_REPORT_DIR = ROOT / "scripts" / "reports"


def _resolve_pyrefly() -> list[str]:
    """返回可执行的 pyrefly 命令前缀。"""
    if shutil.which("pyrefly"):
        return ["pyrefly"]
    return [sys.executable, "-m", "pyrefly"]


def _build_command(args: argparse.Namespace) -> list[str]:
    cmd = _resolve_pyrefly() + ["check", "-c", str(CONFIG)]

    if args.report:
        report_path = Path(args.report)
        if not report_path.is_absolute():
            report_path = ROOT / report_path
        report_path.parent.mkdir(parents=True, exist_ok=True)
        cmd += ["--output", str(report_path), "--output-format", args.output_format]

    if args.summarize:
        cmd.append("--summarize-errors")

    if args.count_errors is not None:
        cmd.append(f"--count-errors={args.count_errors}")

    if args.quiet:
        cmd += ["--progress-bar", "no", "--summary=none"]
    else:
        cmd += ["--progress-bar", "simple"]

    cmd += ["--relative-to", str(ROOT)]
    cmd += args.extra
    return cmd


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="运行 Pyrefly 全项目类型检查（pyrefly check）",
    )
    parser.add_argument(
        "--report",
        metavar="FILE",
        help="将诊断写入文件（默认输出到终端）",
    )
    parser.add_argument(
        "--output-format",
        default="min-text",
        choices=["min-text", "full-text", "json", "github", "junit-xml", "omit-errors"],
        help="配合 --report 使用的输出格式，默认 min-text",
    )
    parser.add_argument(
        "--summarize",
        action="store_true",
        help="按目录汇总错误（传给 pyrefly --summarize-errors）",
    )
    parser.add_argument(
        "--count-errors",
        type=int,
        metavar="N",
        nargs="?",
        const=0,
        help="统计各错误类型数量；不传 N 时列出全部种类",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="关闭进度条与摘要行，适合 CI/重定向",
    )
    parser.add_argument(
        "extra",
        nargs=argparse.REMAINDER,
        help="透传给 pyrefly check 的额外参数（建议用 -- 分隔）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.extra and args.extra[0] == "--":
        args.extra = args.extra[1:]

    cmd = _build_command(args)
    print(f"[pyrefly] cwd={ROOT}")
    print(f"[pyrefly] {' '.join(cmd)}")

    try:
        completed = subprocess.run(cmd, cwd=ROOT, check=False)
    except FileNotFoundError:
        print(
            "未找到 pyrefly。请先安装: pip install pyrefly",
            file=sys.stderr,
        )
        return 127

    if completed.returncode == 0:
        print("[pyrefly] 检查通过，未发现类型错误")
    elif completed.returncode == 1:
        print("[pyrefly] 检查完成，存在类型错误（exit 1）", file=sys.stderr)
    else:
        print(f"[pyrefly] 检查失败（exit {completed.returncode}）", file=sys.stderr)
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
