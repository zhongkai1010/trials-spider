"""验证 NMPA 药品数据查询 (category=yp) 流程步骤 1–3.

基于 ``test_open_nmpa_datasearch_yp.py``，单次打开浏览器顺序执行各步并做 UI 断言；
不含接口监听、不含步骤 4 及以后。

直接运行:
    python tests/company/test_verify_nmpa_datasearch_yp_steps.py

步骤验收:
    1. 打开目标页并加载完成
    2. 关闭 intro.js 遮罩（若有）
    3. banner 分类下拉选第 5 项（药品生产企业）
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from playwright.sync_api import Page, sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent
_tests_company = Path(__file__).resolve().parent
for p in (_project_root, _tests_company):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import test_open_nmpa_datasearch_yp as nmpa  # noqa: E402

from common.browser import BrowserConfig  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402


@dataclass
class StepResult:
    """单步验收结果."""

    step: int
    description: str
    passed: bool
    detail: str = ""


@dataclass
class FlowReport:
    """全流程验收报告."""

    results: list[StepResult] = field(default_factory=list)

    def add(self, result: StepResult) -> None:
        self.results.append(result)

    @property
    def all_passed(self) -> bool:
        return all(r.passed for r in self.results)

    def print_summary(self) -> None:
        print("-" * 60)
        print("  步骤验收摘要")
        for r in self.results:
            mark = "通过" if r.passed else "失败"
            line = f"  步骤 {r.step}: [{mark}] {r.description}"
            if r.detail:
                line += f" — {r.detail}"
            print(line)
        print("-" * 60)
        if self.all_passed:
            print("  全部步骤通过")
        else:
            failed = [r.step for r in self.results if not r.passed]
            print(f"  未通过步骤: {failed}")


def log_step(step: int, desc: str) -> None:
    """打印步骤分隔线."""
    nmpa.log_step(step, desc)


def _assert_true(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def verify_open_target_page(page: Page, browser_config: BrowserConfig) -> None:
    """步骤 1：打开首页并校验 URL 与页面可加载."""
    print(f"  正在打开: {nmpa.TARGET_URL}")
    page.goto(nmpa.TARGET_URL, timeout=browser_config.page_timeout)
    nmpa.wait_page_fully_loaded(page)
    _assert_true(nmpa.TARGET_URL.split("#")[0] in page.url or "nmpa.gov.cn" in page.url, "未进入 NMPA 域名")
    title = page.title()
    _assert_true(bool(title.strip()), "页面标题为空")


def verify_dismiss_intro(page: Page) -> None:
    """步骤 2：关闭 intro 遮罩（无遮罩亦视为通过）."""
    nmpa.dismiss_introjs_overlay_if_present(page)


def verify_click_drug_manufacturer(page: Page) -> None:
    """步骤 3：banner 下拉选第 5 项（药品生产企业）.

    调试时直接改下方选择器与 wait_ms。
    """
    wait_ms = 30_000

    # 点开 banner 分类下拉
    trigger = page.locator(
        "#home > main > div.banner > div.banner-search.hidden-xs-only > div "
        "> div.el-select.search-select > div.el-input.el-input--suffix > span"
    ).first
    trigger.wait_for(state="visible", timeout=wait_ms)
    trigger.click(timeout=wait_ms)
    print("  已点击 banner 分类下拉")

    # 选下拉第 5 项
    option = page.locator(
        "#home > main > div.banner > div.banner-search.hidden-xs-only > div "
        "> div.el-select.search-select > div.el-select-dropdown.el-popper "
        "> div.el-scrollbar > div.el-select-dropdown__wrap.el-scrollbar__wrap "
        "> ul > li:nth-child(5)"
    ).first
    option.wait_for(state="visible", timeout=wait_ms)
    option.click(timeout=wait_ms)
    print("  已点击下拉第 5 项")

    nmpa.wait_page_fully_loaded(page)


def _run_step(
    report: FlowReport,
    step: int,
    description: str,
    action: Callable[[], Any],
    *,
    stop_on_fail: bool = True,
) -> Any | None:
    """执行单步并在报告中记录结果."""
    log_step(step, description)
    try:
        result = action()
        detail = result if isinstance(result, str) else ""
        report.add(StepResult(step, description, True, detail))
        return result
    except Exception as exc:
        report.add(StepResult(step, description, False, str(exc)))
        print(f"  验收失败: {exc}")
        if stop_on_fail:
            raise
        return None


def main() -> int:
    """执行步骤 1–3 验收；返回进程退出码（0 全部通过，1 存在失败）."""
    browser_config = nmpa.load_test_browser_config()

    print("=" * 60)
    print("  NMPA (yp) 流程步骤验收 — 步骤 1–3")
    print("=" * 60)
    print(f"  目标 URL: {nmpa.TARGET_URL}")
    print("-" * 60)

    report = FlowReport()
    exit_code = 0

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        context = create_browser_context(browser, browser_config)
        page = create_browser_page(context)
        print("  浏览器已启动")

        try:
            _run_step(
                report,
                1,
                "打开目标页并等待加载完成",
                lambda: verify_open_target_page(page, browser_config),
            )
            print(f"  页面标题: {page.title()}")

            _run_step(report, 2, "关闭 intro.js 新手引导遮罩（若有）", lambda: verify_dismiss_intro(page))

            _run_step(
                report,
                3,
                "banner 分类下拉选第 5 项",
                lambda: verify_click_drug_manufacturer(page),
            )
        except Exception:
            exit_code = 1
        finally:
            if not report.results:
                report.add(StepResult(0, "流程未启动", False, "前置步骤异常退出"))
            report.print_summary()
            print("  按 Enter 关闭浏览器...")
            input()
            context.close()
            browser.close()
            print("  浏览器已关闭")

    if report.all_passed and exit_code == 0:
        return 0
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        raise SystemExit(1) from None
