# Python 环境查看指南

## 📋 查看 Python 版本

### 方法一：命令行查看

```bash
# 查看 Python 版本
python --version
# 输出: Python 3.13.0

# 查看详细版本信息
python -V
```

### 方法二：交互式查看

```bash
# 进入 Python 交互式环境
python

# 在 Python 中执行
>>> import sys
>>> print(sys.version)
# 输出: 3.13.0 (tags/v3.13.0:0c432df8c1, Oct  2 2024, 14:45:24) [MSC v.1939 64 bit (AMD64)]

# 查看版本信息（详细）
>>> sys.version_info
# 输出: sys.version_info(major=3, minor=13, micro=0, releaselevel='final', serial=0)
```

### 方法三：直接查看安装路径的版本

```bash
# 查找 Python 可执行文件
where python
# 输出: C:\Users\zhong\AppData\Local\Programs\Python\Python313\python.exe

# 检查是 32 位还是 64 位
python -c "import sys; print(sys.maxsize > 2**32 and '64 bit' or '32 bit')"
# 输出: 64 bit
```

---

## 📁 查看 Python 安装位置

### 方法一：命令行查看

```bash
# Windows
where python
where python3

# 输出示例:
# C:\Users\YourName\AppData\Local\Programs\Python\Python313\python.exe

# macOS/Linux
which python
which python3
```

### 方法二：在 Python 中查看

```python
import sys

# 查看 Python 可执行文件路径
print("Python 可执行文件:")
print(sys.executable)

# 输出示例:
# C:\Users\zhong\AppData\Local\Programs\Python\Python313\python.exe

# 查看 Python 安装路径
print("\nPython 安装目录:")
print(sys.prefix)

# 输出示例:
# C:\Users\zhong\AppData\Local\Programs\Python\Python313

# 查看标准库路径
print("\n标准库路径:")
for path in sys.path[:3]:  # 只显示前3个
    print(path)
```

### 方法三：查看 site-packages 路径（第三方库安装位置）

```python
import site

print("第三方库安装位置:")
for path in site.getsitepackages():
    print(path)

# 输出示例:
# C:\Users\zhong\AppData\Local\Programs\Python\Python313\Lib\site-packages
```

---

## 📦 查看已安装的包

### 方法一：使用 pip list（推荐）

```bash
# 查看所有已安装的包
pip list

# 输出示例:
# Package         Version
# --------------- ---------
# beautifulsoup4  4.14.2
# certifi         2024.8.30
# lxml             6.0.0
# pip              25.1.1
# requests         2.32.3
# soupsieve        2.8.2

# 查看过期（可更新）的包
pip list --outdated

# 只显示包名，不显示版本
pip list --format=freeze

# 输出示例:
# beautifulsoup4==4.14.2
# certifi==2024.8.30
# lxml==6.0.0
```

### 方法二：导出依赖列表到文件

```bash
# 导出所有包到 requirements.txt
pip freeze > requirements.txt

# 查看文件内容
type requirements.txt  # Windows
cat requirements.txt   # macOS/Linux

# 从文件安装依赖（在新环境）
pip install -r requirements.txt
```

### 方法三：使用 pip show 查看特定包信息

```bash
# 查看某个包的详细信息
pip show requests

# 输出示例:
# Name: requests
# Version: 2.32.3
# Summary: Python HTTP for Humans.
# Home-page: https://requests.readthedocs.io
# Author: Kenneth Reitz
# Author-email: me@kennethreitz.com
# License: Apache 2.0
# Location: C:\Users\zhong\AppData\Local\Programs\Python\Python313\Lib\site-packages
# Requires: certifi, charset-normalizer, idna, urllib3

# 查看包的安装位置
pip show -f requests

# 只显示安装位置
pip show -f requests | findstr "Location"  # Windows
pip show -f requests | grep "Location"     # macOS/Linux
```

### 方法四：在 Python 中查看

```python
# 方法1: 使用 pkg_resources
import pkg_resources

installed_packages = pkg_resources.working_set
print("已安装的包:")
for package in installed_packages:
    print(f"{package.project_name}=={package.version}")

# 方法2: 使用 importlib.metadata (Python 3.8+)
import importlib.metadata

print("\n使用 importlib.metadata:")
for dist in importlib.metadata.distributions():
    print(f"{dist.metadata['Name']}=={dist.version}")
```

---

## 🔍 查找包的具体位置

### 查找某个包的安装路径

```bash
# 方法1: 使用 pip show
pip show requests | findstr "Location"
# 输出: Location: C:\Users\zhong\...\Lib\site-packages

# 方法2: 在 Python 中查看
python -c "import requests; import os; print(os.path.dirname(requests.__file__))"

# 方法3: 列出包的所有文件
pip show -f requests
# 会显示该包的所有文件列表
```

### 在 Python 中动态查找

```python
import sys
import importlib

# 查找包的路径
package_name = 'requests'
spec = importlib.util.find_spec(package_name)
if spec is not None:
    print(f"{package_name} 的位置:")
    print(spec.origin)
```

---

## 📊 查看当前项目使用的包

### 查看虚拟环境中的包

```bash
# 激活虚拟环境（如果使用）
venv\Scripts\activate  # Windows
source venv/bin/activate  # macOS/Linux

# 查看虚拟环境中的包
pip list

# 对比系统环境和虚拟环境
# 在虚拟环境中
pip list  # 只显示虚拟环境的包

# 在系统环境中
pip list  # 显示全局安装的包
```

---

## 🛠️ 实用命令组合

### 一键查看所有信息

```bash
# 创建 info.py 文件，包含以下内容
echo import sys, site > info.py
echo print("Python 版本:", sys.version) >> info.py
echo print("安装路径:", sys.executable) >> info.py
echo print("库路径:") >> info.py
echo for p in site.getsitepackages(): print("  ", p) >> info.py

# 运行
python info.py
```

### 完整的 Python 环境信息脚本

创建 `check_env.py`:

```python
import sys
import platform
import site

print("=" * 60)
print("Python 环境信息")
print("=" * 60)

print(f"\n【Python 版本】")
print(f"版本: {sys.version}")
print(f"版本信息: {sys.version_info}")
print(f"平台: {platform.platform()}")

print(f"\n【安装位置】")
print(f"可执行文件: {sys.executable}")
print(f"前缀路径: {sys.prefix}")
print(f"标准库路径: {sys.path[0]}")

print(f"\n【第三方库路径】")
for path in site.getsitepackages():
    print(f"  {path}")

print(f"\n【搜索路径】(前5个)")
for path in sys.path[:5]:
    print(f"  {path}")

print("\n" + "=" * 60)
```

运行：

```bash
python check_env.py
```

---

## 📋 检查特定包是否已安装

```bash
# 方法1: 使用 pip show
pip show package_name
# 如果包已安装，会显示信息；如果未安装，会显示 "not found"

# 方法2: 尝试导入
python -c "import package_name; print('已安装')"
# 如果失败，说明包未安装

# 方法3: 在 Python 中检查
python -c "try:
    import package_name
    print('已安装')
except ImportError:
    print('未安装')"
```

---

## 🎯 快速参考

### 常用命令速查表

| 需求                     | 命令                                      |
| ------------------------ | ----------------------------------------- |
| 查看 Python 版本         | `python --version`                        |
| 查看 Python 路径         | `where python` (Windows)                  |
| 查看所有包               | `pip list`                                |
| 查看包详细信息           | `pip show package_name`                   |
| 导出依赖                 | `pip freeze > requirements.txt`           |
| 查看第三方库路径         | `python -m site`                          |
| 检查包是否安装           | `pip show package_name`                   |
| 查看所有 Python 安装位置 | `python -c "import sys; print(sys.path)"` |

---

## 💡 实用技巧

### 1. 比较两个环境的差异

```bash
# 在环境 A 中导出
pip freeze > env_a.txt

# 在环境 B 中导出
pip freeze > env_b.txt

# 比较差异（Windows PowerShell）
Compare-Object (Get-Content env_a.txt) (Get-Content env_b.txt)
```

### 2. 查看包的大小

```bash
# 列出已安装包的大小（需要额外工具）
pip list | findstr bytes  # 这个功能 pip 不直接提供

# 使用 pkg_resources (Python 脚本)
python -c "import pkg_resources; dists = pkg_resources.working_set; \
total_size = sum(d.get_metadata_lines('RECORD') for d in dists); \
print(f'总安装大小: {total_size} 文件')"
```

### 3. 清理未使用的包

```bash
# 查看哪些包可以卸载（需要 pip-autoremove）
pip install pip-autoremove
pip-autoremove requests -y

# 或者使用 pip-autoremove 工具
pip install pip-tools
```

---

## 📝 当前本机信息

运行以下命令查看你的本机信息：

```bash
# 一键获取所有信息
python check_env.py
pip list
```

或者分别运行：

```bash
# 查看版本
python --version

# 查看安装路径
where python

# 查看所有包
pip list

# 查看包详细信息
pip show requests
```

---

## 🔗 相关资源

- **pip 官方文档**: https://pip.pypa.io/en/stable/
- **Python 环境管理**: https://docs.python.org/3/library/venv.html
- **虚拟环境指南**: https://docs.python.org/3/tutorial/venv.html
