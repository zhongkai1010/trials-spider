# Playwright 命令说明

## 📦 两条命令的作用

### 1. `pip install pytest-playwright`

**作用**: 安装 pytest-playwright 这个 Python 包

**详细信息**:

- 📚 **包名**: pytest-playwright
- 🔗 **官方文档**: https://playwright.dev/python/
- 📦 **安装内容**:
  - Python 包（pytest-playwright）
  - Playwright 核心库
  - pytest 插件

**安装到**:

- Python 包位置: `site-packages/pytest_playwright/`
- 提供 pytest fixtures 和测试框架支持

**依赖关系**:

```
pytest-playwright
├── playwright (核心库)
├── pytest (测试框架)
└── other dependencies
```

---

### 2. `playwright install`

**作用**: 下载并安装浏览器驱动程序

**详细信息**:

- 🌐 **下载内容**: 浏览器二进制文件（Chromium、Firefox、WebKit）
- 📍 **安装位置**: 用户目录下的 `.playwright/` 文件夹
- 💾 **文件大小**: 约 300-500MB（取决于安装的浏览器）

**默认会安装**:

- ✅ Chromium（基于 Chrome）
- ✅ Firefox
- ✅ WebKit（基于 Safari）

**命令选项**:

```bash
# 安装所有浏览器
playwright install

# 只安装 Chromium
playwright install chromium

# 只安装 Firefox
playwright install firefox

# 只安装 WebKit
playwright install webkit

# 安装特定浏览器版本
playwright install chromium --with-deps

# 查看已安装的浏览器
playwright install --help
```

---

## 🔄 为什么需要两步？

### 第一步：安装 Python 包

```bash
pip install pytest-playwright
```

- 安装 Python 代码
- 安装 API 接口
- 安装 pytest 集成

### 第二步：安装浏览器驱动

```bash
playwright install
```

- 下载浏览器可执行文件
- 配置浏览器环境
- 确保浏览器可以使用

**类比理解**:

- **pip install**: 安装"遥控器"（Python 控制代码）
- **playwright install**: 安装"电视"（浏览器程序）

---

## 📋 完整的安装流程

### 标准安装步骤

```bash
# 1. 安装 Python 包
pip install pytest-playwright

# 2. 安装浏览器
playwright install

# 3. 验证安装
python -c "from playwright.sync_api import sync_playwright; print('安装成功')"
```

### 安装路径对比

| 安装步骤             | 安装内容     | 位置             |
| -------------------- | ------------ | ---------------- |
| `pip install`        | Python 代码  | `site-packages/` |
| `playwright install` | 浏览器二进制 | `~/.playwright/` |

---

## 🛠️ 命令详解

### `pip install pytest-playwright` 详解

```bash
# 完整命令
pip install pytest-playwright

# 等价于
pip install pytest-playwright pytest playwright

# 输出示例
# Collecting pytest-playwright
# Downloading pytest_playwright-0.3.3-py3-none-any.whl
# Collecting playwright>=1.20
# Installing collected packages: playwright, pytest-playwright
# Successfully installed playwright-1.40.0 pytest-playwright-0.3.3
```

**安装的内容**:

- ✅ playwright - 核心库
- ✅ pytest-playwright - pytest 插件
- ✅ 自动安装依赖（如 pytest, greenlet 等）

---

### `playwright install` 详解

```bash
# 完整命令
playwright install

# 或者指定浏览器
playwright install chromium firefox webkit

# 输出示例
# Installing browsers...
# Downloading chromium - 148.4 MB
# [████████████████████████] 100%
# Installed browsers successfully
```

**下载的文件**:

```
~/.playwright/
├── browsers/
│   ├── chromium-*/ (Chromium 浏览器)
│   ├── firefox-*/ (Firefox 浏览器)
│   └── webkit-*/ (WebKit 浏览器)
└── driver/
    └── playwright.cmd (Windows) / playwright.sh (Linux/Mac)
```

**文件大小参考**:

- Chromium: ~150MB
- Firefox: ~80MB
- WebKit: ~120MB
- **总计**: ~350MB

---

## 📖 使用示例

### 基本使用

```python
from playwright.sync_api import sync_playwright

def run(playwright):
    browser = playwright.chromium.launch()
    page = browser.new_page()
    page.goto("https://example.com")
    print(page.title())
    browser.close()

with sync_playwright() as playwright:
    run(playwright)
```

### 使用 pytest-playwright

```python
# test_example.py
from playwright.sync_api import Page, expect

def test_homepage(page: Page):
    page.goto("https://example.com")
    expect(page).to_have_title("Example Domain")
```

**运行测试**:

```bash
pytest test_example.py
```

---

## 🔍 验证安装

### 检查 Python 包

```bash
# 查看是否安装
pip show playwright
pip show pytest-playwright

# 导入测试
python -c "import playwright; print(playwright.__version__)"
```

### 检查浏览器安装

```bash
# 查看已安装的浏览器
playwright --version

# 列出浏览器
ls ~/.playwright/browsers/  # Linux/Mac
dir %USERPROFILE%\.playwright\browsers  # Windows
```

### 完整检查脚本

```python
# check_playwright.py
import os
from pathlib import Path

print("=" * 60)
print("Playwright 安装检查")
print("=" * 60)

# 1. 检查 Python 包
try:
    import playwright
    print(f"✓ playwright 版本: {playwright.__version__}")
except ImportError:
    print("✗ playwright 未安装")

try:
    import pytest_playwright
    print(f"✓ pytest-playwright 已安装")
except ImportError:
    print("✗ pytest-playwright 未安装")

# 2. 检查浏览器
home = Path.home()
playwright_dir = home / ".playwright"
if playwright_dir.exists():
    print(f"\n✓ 浏览器安装目录: {playwright_dir}")

    browsers_dir = playwright_dir / "browsers"
    if browsers_dir.exists():
        browsers = list(browsers_dir.iterdir())
        print(f"✓ 已安装 {len(browsers)} 个浏览器:")
        for browser in browsers:
            print(f"  - {browser.name}")
    else:
        print("\n✗ 未找到浏览器二进制文件")
else:
    print("\n✗ 浏览器未安装，运行: playwright install")

print("=" * 60)
```

运行：

```bash
python check_playwright.py
```

---

## ⚠️ 常见问题

### 问题 1: 网络问题导致下载失败

**解决方案**:

```bash
# 使用镜像源
export PLAYWRIGHT_DOWNLOAD_HOST=https://npmmirror.com/mirrors/playwright
playwright install

# 或配置环境变量
set PLAYWRIGHT_DOWNLOAD_HOST=https://npmmirror.com/mirrors/playwright
playwright install
```

### 问题 2: 权限问题

**Windows**:

```bash
# 以管理员身份运行 PowerShell
playwright install chromium
```

**Linux**:

```bash
# 可能需要安装依赖
playwright install-deps
playwright install
```

### 问题 3: 只想安装一个浏览器

```bash
# 只安装 Chromium（最快，最小）
playwright install chromium

# 在代码中只使用 Chromium
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    # ...
```

---

## 📊 对比其他工具

| 特性         | Playwright   | Selenium   |
| ------------ | ------------ | ---------- |
| 安装复杂度   | 简单（2 步） | 简单       |
| 浏览器驱动   | 自动管理     | 需手动配置 |
| 浏览器大小   | ~350MB       | ~150MB     |
| 速度         | 快           | 较慢       |
| 跨浏览器支持 | ✅ 是        | ✅ 是      |
| API 质量     | 现代         | 传统       |

---

## 🎯 快速开始完整流程

```bash
# 1. 安装 Python 包
pip install pytest-playwright

# 2. 安装浏览器（只安装 Chromium 最快）
playwright install chromium

# 3. 创建测试文件
cat > test_example.py << 'EOF'
from playwright.sync_api import Page, expect

def test_example(page: Page):
    page.goto("https://example.com")
    expect(page).to_have_title("Example Domain")
EOF

# 4. 运行测试
pytest test_example.py
```

---

## 📚 相关资源

- **Playwright 官网**: https://playwright.dev/python/
- **GitHub**: https://github.com/microsoft/playwright
- **API 文档**: https://playwright.dev/python/docs/api/class-page
- **pytest-playwright**: https://github.com/microsoft/playwright-python

---

## 💡 总结

### 两条命令的完整作用

1. **`pip install pytest-playwright`**

   - ✅ 安装 Python 包
   - ✅ 提供 API 接口
   - ✅ 集成 pytest 测试框架

2. **`playwright install`**
   - ✅ 下载浏览器二进制文件
   - ✅ 配置浏览器环境
   - ✅ 确保可以启动浏览器

**必须两步都执行**，才能完整使用 Playwright 进行自动化测试！
