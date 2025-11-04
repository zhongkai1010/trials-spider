import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from common.firefox import (
    new_context,
    launch_persistent_context,
)


def test_new_context():
    """测试 new_context() - 独立模式"""
    print("===== 开始: Firefox new_context() 测试 =====")

    with sync_playwright() as playwright:
        # 创建 Firefox 浏览器实例
        browser = playwright.firefox.launch(headless=False, slow_mo=500)

        # ============ 测试: 独立模式（隐私模式）============
        print("\n【测试: 独立模式】")
        print("创建独立模式上下文（数据完全隔离）...")
        context = new_context(
            browser,
            geolocation={
                "latitude": 39.9042,  # 北京纬度
                "longitude": 116.4074,  # 北京经度
                "accuracy": 100,
            },
            firefox_version="121.0",
            os_platform="Windows NT 10.0; Win64; x64",
            locale="zh-CN",
        )
        page = context.new_page()
        page.goto("https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp")
        print("独立模式页面已打开，请查看浏览器...")
        print("已设置地理位置、Firefox 版本、操作系统、语言等参数")
        input("请按回车键继续下一个测试...")
        page.close()
        context.close()
        browser.close()

        print("\n===== 完成: Firefox new_context() 测试 =====")


def test_launch_persistent_context():
    """测试 launch_persistent_context() - 持久化模式"""
    print("===== 开始: Firefox launch_persistent_context() 测试 =====")

    # 设置用户数据目录路径
    project_root = Path(__file__).parent.parent
    user_data_dir = project_root / "tests" / "firefox_user_data"

    with sync_playwright() as playwright:
        # ============ 测试: 持久化模式（共享用户数据）============
        print("\n【测试: 持久化模式】")
        print(f"使用用户数据目录: {user_data_dir}")
        print("创建持久化上下文（数据会保存到用户数据目录）...")
        context = launch_persistent_context(
            playwright,
            user_data_dir=str(user_data_dir),
            headless=False,
            slow_mo=500,
            geolocation={
                "latitude": 39.9042,  # 北京纬度
                "longitude": 116.4074,  # 北京经度
                "accuracy": 100,
            },
            firefox_version="121.0",
            os_platform="Windows NT 10.0; Win64; x64",
            locale="zh-CN",
        )
        page = context.new_page()
        page.goto("https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp")
        print("持久化模式页面已打开，请查看浏览器...")
        print(f"用户数据将保存在: {user_data_dir}")
        print("关闭浏览器后，数据不会清除，下次打开会保留")
        input("请按回车键结束测试...")
        page.close()
        context.close()

        print("\n===== 完成: Firefox launch_persistent_context() 测试 =====")


def main():
    """主函数：运行所有测试"""
    print("=" * 60)
    print("Firefox 浏览器上下文测试")
    print("=" * 60)

    # 测试 1: new_context() - 独立模式
    test_new_context()

    print("\n" + "=" * 60 + "\n")

    # 测试 2: launch_persistent_context() - 持久化模式
    test_launch_persistent_context()

    print("\n" + "=" * 60)
    print("所有测试完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()
