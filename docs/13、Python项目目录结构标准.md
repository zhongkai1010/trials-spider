# Python 项目目录结构标准

## 📋 概述

本文档基于 [The Hitchhiker's Guide to Python](https://docs.python-guide.org/writing/structure/) 的最佳实践，说明如何组织 Python 项目的目录结构。良好的项目结构能够：

- 提高代码的可维护性和可读性
- 便于团队协作和代码审查
- 降低项目复杂度
- 提升项目的专业度和可信度

---

## 🏗️ 标准项目结构

### 推荐的项目结构

```text
项目根目录/
├── README.md              # 项目说明文档
├── LICENSE                # 许可证文件
├── setup.py               # 包安装和分发配置（可选）
├── requirements.txt       # 项目依赖列表
├── pyproject.toml         # 现代 Python 项目配置（可选）
├── .gitignore             # Git 忽略文件配置
├── 项目模块/              # 核心代码目录
│   ├── __init__.py
│   ├── core.py
│   └── helpers.py
├── docs/                  # 项目文档目录
│   ├── conf.py
│   └── index.rst
├── tests/                 # 测试代码目录
│   ├── __init__.py
│   ├── test_basic.py
│   └── test_advanced.py
└── scripts/               # 工具脚本目录（可选）
    └── manage.py
```

---

## 📁 目录和文件说明

### 1. 核心模块目录

| 位置 | `./项目模块/` 或 `./项目模块.py` |
| ---- | -------------------------------- |
| 用途 | 存放项目的核心代码               |

**说明**：

- 如果模块包含多个文件，应创建目录：

  ```text
  ./sample/
  ```

- 如果模块只有一个文件，可以直接放在根目录：

  ```text
  ./sample.py
  ```

- **不要**将核心代码放在 `src/` 或 `python/` 等模糊的子目录中

### 2. LICENSE 文件

| 位置 | `./LICENSE`    |
| ---- | -------------- |
| 用途 | 法律声明和版权 |

**重要性**：

- 这是除了源代码外最重要的文件
- 包含完整的许可证文本和版权声明
- 如果不确定使用哪种许可证，可访问 [choosealicense.com](https://choosealicense.com/)
- 没有许可证的代码会限制他人使用和贡献

### 3. setup.py

| 位置 | `./setup.py`     |
| ---- | ---------------- |
| 用途 | 包安装和分发管理 |

**说明**：

- 如果模块包在根目录，`setup.py` 也应该在根目录
- 用于定义包的元数据、依赖关系和安装方式
- 对于简单的项目，可以使用 `pyproject.toml` 替代

### 4. requirements.txt

| 位置 | `./requirements.txt` |
| ---- | -------------------- |
| 用途 | 项目依赖列表         |

**说明**：

- 应放在项目根目录
- 指定项目所需的依赖包及其版本
- 用于开发和测试环境的依赖管理
- 如果项目没有开发依赖，或通过 `setup.py` 管理，此文件可选

**示例**：

```txt
requests>=2.28.0
beautifulsoup4>=4.11.0
pytest>=7.0.0
```

### 5. 文档目录 (docs/)

| 位置 | `./docs/`    |
| ---- | ------------ |
| 用途 | 项目参考文档 |

**说明**：

- 存放项目的详细文档
- 可以包含 API 文档、使用指南、架构说明等
- 建议使用 Sphinx 等工具生成文档

### 6. 测试目录 (tests/)

| 位置 | `./test_模块名.py` 或 `./tests/` |
| ---- | -------------------------------- |
| 用途 | 单元测试和集成测试               |

**说明**：

- 小型项目可以只有一个测试文件：

  ```text
  ./test_sample.py
  ```

- 大型项目应使用测试目录：

  ```text
  tests/
  ├── test_basic.py
  └── test_advanced.py
  ```

**测试导入上下文**：

创建 `tests/context.py` 文件以提供导入上下文：

```python
import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import sample
```

在测试模块中导入：

```python
from .context import sample
```

这种方式无论安装方式如何都能正常工作。

### 7. Makefile（可选）

| 位置 | `./Makefile` |
| ---- | ------------ |
| 用途 | 通用管理任务 |

**说明**：

- 用于定义项目的常用任务
- 即使不是 C 语言项目，Makefile 也很有用

**示例**：

```makefile
init:
    pip install -r requirements.txt

test:
    pytest tests

.PHONY: init test
```

其他管理脚本（如 `manage.py`、`fabfile.py`）也应放在根目录。

---

## 🎯 代码结构的关键原则

### 1. 避免循环依赖

**问题示例**：

- `furn.py` 中的 `Table` 和 `Chair` 需要从 `workers.py` 导入 `Carpenter`
- `workers.py` 中的 `Carpenter` 需要从 `furn.py` 导入 `Table` 和 `Chair`

**解决方案**：

- 重新设计模块结构，消除循环依赖
- 使用依赖注入
- 将共同依赖提取到独立模块

### 2. 减少隐藏耦合

**问题**：

- 修改 `Table` 的实现会破坏 20 个不相关的测试
- 因为 `Carpenter` 的代码对 `Table` 有太多假设

**解决方案**：

- 明确接口和契约
- 使用依赖注入而非直接导入
- 编写清晰的文档说明依赖关系

### 3. 避免过度使用全局状态

**问题**：

- 多个模块依赖全局变量
- 难以追踪状态变化

**解决方案**：

- 显式传递参数
- 使用配置对象
- 限制全局状态的使用范围

### 4. 使用上下文管理器

**示例**：

```python
# 文件操作
with open('file.txt') as f:
    contents = f.read()

# 数据库连接
with database_connection() as conn:
    cursor = conn.cursor()
    cursor.execute(query)
```

**实现方式**：

- **类方式**：

  ```python
  class CustomOpen:
      def __init__(self, filename):
          self.file = open(filename)

      def __enter__(self):
          return self.file

      def __exit__(self, ctx_type, ctx_value, ctx_traceback):
          self.file.close()
  ```

- **函数方式**（使用 `contextlib`）：

  ```python
  from contextlib import contextmanager

  @contextmanager
  def custom_open(filename):
      f = open(filename)
      try:
          yield f
      finally:
          f.close()
  ```

### 5. 动态类型的最佳实践

**避免的问题**：

```python
# ❌ 不好：同一变量名用于不同类型
a = 1
a = 'a string'
def a():
    pass
```

**推荐做法**：

```python
# ✅ 好：使用有意义的变量名
count = 1
msg = 'a string'
def func():
    pass
```

**字符串拼接**：

```python
# ❌ 不好：低效的字符串拼接
nums = ""
for n in range(20):
    nums += str(n)

# ✅ 好：使用列表和 join
nums = [str(n) for n in range(20)]
print("".join(nums))
```

### 6. 可变和不可变类型

**关键点**：

- **可变类型**：列表、字典等，可以原地修改
- **不可变类型**：整数、字符串、元组等，不能原地修改
- 可变类型不能用作字典键
- 字符串是不可变的，拼接时应使用列表 + `join()`

---

## 📝 本项目的目录结构

基于上述标准，本项目（spider-trials）的结构如下：

```text
spider-trials/
├── README.md              # 项目说明（待创建）
├── LICENSE                # 许可证（待创建）
├── requirements.txt       # 项目依赖
├── Pipfile               # Pipenv 依赖管理
├── Pipfile.lock          # Pipenv 锁定文件
├── pyproject.toml         # 项目配置
├── pyrightconfig.json     # 类型检查配置
├── .pylintrc              # 代码检查配置
├── apps/                  # 应用程序目录
│   ├── cde_scraper/      # CDE 数据采集
│   ├── cde_parser/       # CDE 数据解析
│   ├── ctr_scraper/      # CTR 数据采集
│   ├── ctr_download/     # CTR 页面下载
│   ├── ctr_parser/       # CTR 数据解析
│   └── ...
├── common/                # 公共模块
│   ├── browser.py        # 浏览器工具
│   ├── log.py            # 日志工具
│   └── sqlite.py         # 数据库工具
├── docs/                  # 项目文档
│   ├── 01、CDE临床试验数据采集程序说明.md
│   ├── 02、CDE临床试验数据解析程序说明.md
│   └── ...
├── tests/                 # 测试代码
│   ├── test_browser.py
│   ├── test_config.py
│   └── ...
├── scripts/               # 工具脚本
│   ├── run_all.bat
│   └── ...
└── data/                  # 数据目录
    ├── cde/
    └── ctr/
```

**特点**：

- ✅ 核心代码模块化（`apps/`、`common/`）
- ✅ 文档集中管理（`docs/`）
- ✅ 测试代码独立（`tests/`）
- ✅ 配置文件在根目录
- ✅ 依赖管理文件齐全

---

## 🔗 参考资源

- [The Hitchhiker's Guide to Python - Project Structure](https://docs.python-guide.org/writing/structure/)
- [Python Packaging User Guide](https://packaging.python.org/)
- [PEP 8 -- Style Guide for Python Code](https://peps.python.org/pep-0008/)
- [PEP 517 -- Build System](https://peps.python.org/pep-0517/)

---

## 📌 注意事项

1. **第一印象很重要**：清晰的项目结构能提升项目的专业度
2. **保持一致性**：整个项目应遵循统一的结构规范
3. **文档先行**：良好的 README 和文档能帮助他人快速理解项目
4. **测试驱动**：完善的测试结构能提高代码质量
5. **持续改进**：根据项目发展调整结构，但保持核心原则不变

---

## 更新记录

最后更新：2024 年
