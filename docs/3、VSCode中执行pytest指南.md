# VSCode 中执行 pytest 完整指南

## 🚀 快速开始

在 VSCode 中执行 pytest 有多种方式，我为你整理出最简单有效的方法：

---

## 方法一：使用 VSCode 内置测试功能（推荐）

### 1. 安装 Python 扩展

首先确保安装了 Python 扩展：

1. 打开扩展面板（`Ctrl+Shift+X`）
2. 搜索 "Python"（微软官方）
3. 安装

### 2. 配置 pytest

VSCode 会 **自动识别** `test_*.py` 文件，并在文件中显示运行按钮。

**操作步骤**：

1. 打开 `test_example.py` 文件
2. 你会看到测试函数上方有 ▶️ 按钮
3. 点击按钮即可运行测试

---

## 方法二：使用 VSCode 终端

### 1. 打开终端

- 快捷键：`Ctrl+``（反引号）
- 或者：菜单 → 终端 → 新建终端

### 2. 运行命令

```bash
# 运行所有测试
pytest test_example.py

# 运行特定测试
pytest test_example.py::test_has_title

# 详细输出
pytest test_example.py -v

# 显示打印输出
pytest test_example.py -s
```

---

## 方法三：配置 launch.json（高级）

### 1. 创建配置文件

按 `F5` 或点击 "运行和调试"，选择 "创建 launch.json 文件"

### 2. 添加 pytest 配置

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Python: pytest",
      "type": "python",
      "request": "launch",
      "module": "pytest",
      "args": ["test_example.py", "-v", "-s"],
      "console": "integratedTerminal",
      "justMyCode": false
    }
  ]
}
```

### 3. 运行

按 `F5` 运行配置

---

## 🎯 详细操作指南

### 在测试文件中运行单个测试

#### 方法 1：点击行号旁的 ▶️

```
test_example.py
├─ def test_has_title(page: Page):  ← 点这里的 ▶️
│    page.goto("https://playwright.dev/")
│    expect(page).to_have_title(re.compile("Playwright"))
│
└─ def test_get_started_link(page: Page):  ← 或这里
```

#### 方法 2：使用 CodeLens

文件顶部会显示：

- **Run Test**
- **Debug Test**

直接点击即可运行

---

### 运行所有测试

#### 方法 1：测试资源管理器

1. 按 `Ctrl+Shift+P`
2. 输入 "Test: Show Test Output"
3. 查看测试列表

#### 方法 2：状态栏

如果已安装 Python Test Explorer，状态栏会显示：

```
🧪 2 tests passed
```

点击可查看详情

---

## 📋 VSCode 快捷键

| 快捷键         | 功能          |
| -------------- | ------------- |
| `Ctrl+``       | 打开/关闭终端 |
| `Ctrl+Shift+Y` | 打开输出面板  |
| `F5`           | 开始调试      |
| `Ctrl+F5`      | 运行而不调试  |

---

## ⚙️ 配置文件说明

### settings.json（工作区设置）

创建 `.vscode/settings.json`：

```json
{
  // Python 配置
  "python.defaultInterpreterPath": "python",

  // pytest 配置
  "python.testing.pytestEnabled": true,
  "python.testing.unittestEnabled": false,
  "python.testing.nosetestsEnabled": false,

  // pytest 参数
  "python.testing.pytestArgs": [".", "-v", "--tb=short"],

  // 自动发现测试
  "python.testing.autoTestDiscoverOnSaveEnabled": true
}
```

### pytest.ini（项目配置）

创建 `pytest.ini` 文件：

```ini
[pytest]
# 测试文件模式
python_files = test_*.py
python_classes = Test*
python_functions = test_*

# 标记
markers =
    slow: 慢速测试（需要较长时间）
    integration: 集成测试

# 输出选项
addopts =
    -v                  # 详细输出
    --tb=short          # 简短的错误回溯
    --strict-markers    # 严格标记检查
    --disable-warnings  # 禁用警告
```

---

## 🐛 调试测试

### 使用断点调试

1. **设置断点**：点击行号左侧（红点）
2. **开始调试**：`F5` 或点击 "Debug Test"
3. **查看变量**：鼠标悬停在变量上
4. **逐步执行**：
   - `F10` - 单步跳过
   - `F11` - 单步进入
   - `Shift+F11` - 单步跳出

### 调试配置示例

```json
{
  "name": "pytest Debug",
  "type": "python",
  "request": "launch",
  "module": "pytest",
  "args": ["test_example.py", "-v", "-s"],
  "console": "integratedTerminal",
  "justMyCode": false,
  "env": {
    "PYTHONPATH": "${workspaceFolder}"
  }
}
```

---

## 🔍 查看测试输出

### 方法 1：终端面板

在终端窗口中查看测试输出：

```
============================= test session starts =============================
collected 2 items

test_example.py::test_has_title[chromium] PASSED                         [ 50%]
test_example.py::test_get_started_link[chromium] PASSED                  [100%]

============================== 2 passed in 7.25s ==============================
```

### 方法 2：输出面板

- 快捷键：`Ctrl+Shift+U`
- 选择 "Python Test Log" 查看详细输出

### 方法 3：测试结果面板

- 点击测试中的 ▶️ 按钮后
- 在顶部会显示测试结果
- 绿色 ✓ 表示通过
- 红色 ✗ 表示失败

---

## 🎨 优化 VSCode 体验

### 推荐扩展

1. **Python** (Microsoft)

   - 官方扩展，必需

2. **Python Test Explorer**

   - 可视化测试树
   - 一键运行所有测试

3. **Error Lens**
   - 在行内显示错误
   - 实时反馈

### 工作区推荐设置

创建 `.vscode/settings.json`：

```json
{
  "python.testing.pytestEnabled": true,
  "python.testing.unittestEnabled": false,

  // 自动格式化
  "editor.formatOnSave": true,
  "python.formatting.provider": "black",

  // 自动导入
  "python.analysis.autoImportCompletions": true,

  // 测试相关
  "python.testing.autoTestDiscoverOnSaveEnabled": true,
  "python.testing.cwd": "${workspaceFolder}",

  // Playwright 专用
  "files.associations": {
    "*.py": "python",
    "conftest.py": "python"
  }
}
```

---

## 📝 实战示例

### 示例 1：运行测试并查看浏览器

```bash
# 在终端中运行
pytest test_example.py -v -s
```

**效果**：

- 打开浏览器窗口
- 可以看到测试操作过程
- 1 秒延迟，方便观察

### 示例 2：调试失败的测试

1. 在测试代码中设置断点
2. 点击 "Debug Test"
3. 浏览器会打开，然后停在断点处
4. 可以查看变量值，逐步执行

### 示例 3：运行特定浏览器

```bash
# 只使用 Chromium
pytest test_example.py -v

# 使用所有浏览器（需要在 conftest.py 中配置）
pytest test_example.py --browser=all
```

---

## 💡 常见问题

### 问题 1：找不到测试

**解决方法**：

```bash
# 检查是否安装了 pytest
pip install pytest pytest-playwright

# 重新加载窗口
Ctrl+Shift+P → "Developer: Reload Window"
```

### 问题 2：测试不会显示 ▶️ 按钮

**解决方法**：

1. 确保文件名为 `test_*.py`
2. 确保函数名以 `test_` 开头
3. 重新打开文件

### 问题 3：浏览器不会显示

**解决方法**：检查 `conftest.py`：

```python
return {
    "headless": False,  # 必须是 False
    "slow_mo": 1000,
}
```

---

## 🎯 快速参考

### 在 VSCode 中运行 pytest

| 操作         | 方法                              |
| ------------ | --------------------------------- |
| 运行单个测试 | 点击函数旁的 ▶️                   |
| 运行所有测试 | 终端运行 `pytest test_example.py` |
| 调试测试     | `F5` 或点击 "Debug Test"          |
| 查看输出     | `Ctrl+Shift+Y`                    |
| 重新加载     | `Ctrl+Shift+P` → "Reload Window"  |

### 常用命令

```bash
# 基本运行
pytest test_example.py

# 详细输出
pytest test_example.py -v

# 显示打印输出
pytest test_example.py -s

# 显示覆盖范围
pytest test_example.py --cov

# 只运行失败的测试
pytest test_example.py --lf
```

---

## 📚 相关文件

- `test_example.py` - 测试文件
- `conftest.py` - pytest 配置
- `.vscode/settings.json` - VSCode 配置（可选）
- `pytest.ini` - pytest 配置（可选）

---

## ✅ 总结

### 最简单的方式

1. **打开测试文件** `test_example.py`
2. **看到 ▶️ 按钮** → 点击运行
3. **查看结果** → 终端输出

就是这么简单！

### 高级方式

1. 配置 `settings.json`
2. 创建 `pytest.ini`
3. 使用调试功能
4. 配置断点

开始测试吧！
