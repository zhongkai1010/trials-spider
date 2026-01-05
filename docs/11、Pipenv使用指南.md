# Pipenv 使用指南

## 📋 概述

`Pipenv` 是 Python 官方推荐的包管理工具，结合了 `pip` 和 `virtualenv` 的功能，并提供了类似 `npm` 或 `yarn` 的依赖管理体验。

**优势**:

- 自动管理虚拟环境
- 自动生成 `Pipfile` 和 `Pipfile.lock`，确保依赖版本一致性
- 支持开发依赖和生产依赖分离
- 更安全的依赖解析

---

## 🚀 安装

### Windows

```powershell
# 使用 pip 安装
pip install pipenv

# 或使用 pipx（推荐）
pipx install pipenv
```

### Linux/macOS

```bash
# 使用 pip 安装
pip install --user pipenv

# 或使用 Homebrew (macOS)
brew install pipenv

# 或使用 pipx
pipx install pipenv
```

### 验证安装

```bash
pipenv --version
```

---

## 🚀 快速开始

### 1. 初始化项目

```bash
# 在项目目录下初始化
cd your_project
pipenv install

# 如果项目已有 Pipfile，会自动创建虚拟环境并安装依赖
```

### 2. 安装包

```bash
# 安装生产依赖
pipenv install package_name

# 安装开发依赖
pipenv install --dev package_name

# 安装指定版本
pipenv install "package_name==1.2.3"

# 从 requirements.txt 迁移
pipenv install -r requirements.txt
```

### 3. 激活虚拟环境

```bash
# 方法1: 使用 pipenv shell（推荐）
pipenv shell

# 方法2: 使用 pipenv run（单次命令）
pipenv run python main.py
pipenv run pip list
```

### 4. 退出虚拟环境

```bash
# 如果使用 pipenv shell
exit
```

---

## 📦 依赖管理

### Pipfile 结构

`Pipfile` 是 Pipenv 的依赖配置文件，类似 `package.json`：

```toml
[[source]]
url = "https://pypi.org/simple"
verify_ssl = true
name = "pypi"

[packages]
requests = "*"
flask = "==2.0.1"

[dev-packages]
pytest = "*"
black = "*"

[requires]
python_version = "3.11"
```

### Pipfile.lock

`Pipfile.lock` 是锁定的依赖版本文件，确保所有环境使用相同版本：

```bash
# 更新 lock 文件
pipenv lock

# 根据 lock 文件安装（生产环境推荐）
pipenv install --ignore-pipfile
```

### 查看依赖

```bash
# 查看依赖树
pipenv graph

# 查看已安装包
pipenv run pip list

# 查看依赖信息
pipenv show package_name
```

### 更新依赖

```bash
# 更新所有依赖
pipenv update

# 更新指定包
pipenv update package_name

# 更新 lock 文件
pipenv lock --update
```

### 卸载包

```bash
# 卸载包
pipenv uninstall package_name

# 卸载所有包
pipenv uninstall --all
```

---

## 🔧 常用操作

### 虚拟环境管理

```bash
# 查看虚拟环境路径
pipenv --venv

# 查看项目根目录
pipenv --where

# 删除虚拟环境
pipenv --rm

# 重新创建虚拟环境
pipenv install --dev
```

### Python 版本管理

```bash
# 指定 Python 版本（创建时）
pipenv install --python 3.11

# 或编辑 Pipfile 中的 python_version
# [requires]
# python_version = "3.11"
```

### 环境变量管理

Pipenv 支持 `.env` 文件自动加载：

```bash
# 创建 .env 文件
echo "API_KEY=your_key" > .env

# Pipenv 会自动加载 .env 文件中的变量
pipenv run python script.py
```

---

## 📝 项目集成示例

### 典型工作流程

```bash
# 1. 初始化项目
pipenv install

# 2. 安装项目依赖
pipenv install requests flask

# 3. 安装开发依赖
pipenv install --dev pytest black

# 4. 激活虚拟环境
pipenv shell

# 5. 开发项目...

# 6. 运行脚本
pipenv run python main.py

# 7. 更新 lock 文件
pipenv lock

# 8. 退出虚拟环境
exit
```

### 在脚本中使用

**Windows 批处理脚本示例**:

```batch
@echo off
call pipenv run python main.py
```

**PowerShell 脚本示例**:

```powershell
pipenv run python main.py
```

**Linux/macOS Shell 脚本示例**:

```bash
#!/bin/bash
pipenv run python main.py
```

### 生产环境部署

```bash
# 1. 安装依赖（忽略 Pipfile，只使用 lock 文件）
pipenv install --ignore-pipfile

# 2. 不安装开发依赖
pipenv install --ignore-pipfile --deploy
```

---

## ⚙️ 高级配置

### 配置 Pipenv

创建或编辑 `~/.pipenv/pipenv.toml`（Linux/macOS）或 `%USERPROFILE%\.pipenv\pipenv.toml`（Windows）：

```toml
[settings]
# 自动加载 .env 文件
auto_load_dotenv = true

# 虚拟环境位置（可选）
venv_location = "~/.virtualenvs"

# 使用系统 Python（不推荐）
use_system_python = false
```

### 自定义源

在 `Pipfile` 中配置多个源：

```toml
[[source]]
url = "https://pypi.org/simple"
verify_ssl = true
name = "pypi"

[[source]]
url = "https://mirrors.aliyun.com/pypi/simple/"
verify_ssl = true
name = "aliyun"
```

### 条件依赖

```toml
[packages]
# 仅 Windows
pywin32 = {version = "*", sys_platform = "win32"}

# 仅 Linux
pyudev = {version = "*", sys_platform = "linux"}
```

---

## 🔍 常见问题

### 1. 虚拟环境创建失败

**问题**: `pipenv install` 提示找不到 Python

**解决方案**:

```bash
# 指定 Python 路径
pipenv install --python C:\Python311\python.exe

# 或使用 py launcher (Windows)
pipenv install --python $(py -3.11 -c "import sys; print(sys.executable)")
```

### 2. Lock 文件更新慢

**问题**: `pipenv lock` 执行时间很长

**解决方案**:

```bash
# 使用并行解析（Pipenv 2022.1.8+）
pipenv lock --pre

# 或跳过安全更新检查
pipenv lock --skip-lock
```

### 3. 依赖冲突

**问题**: 安装包时提示依赖冲突

**解决方案**:

```bash
# 查看依赖树，找出冲突
pipenv graph

# 手动指定兼容版本
pipenv install "package_a>=1.0,<2.0"
```

### 4. 虚拟环境位置

**问题**: 虚拟环境存储在哪里？

**默认位置**:

- Windows: `%USERPROFILE%\.virtualenvs\`
- Linux/macOS: `~/.virtualenvs/`

**自定义位置**:

```bash
# 设置环境变量
export PIPENV_VENV_IN_PROJECT=1  # 在项目目录下创建 .venv
```

---

## 📌 最佳实践

1. **提交 Pipfile 和 Pipfile.lock**: 确保团队使用相同依赖版本
2. **定期更新依赖**: 使用 `pipenv update` 保持依赖最新
3. **分离开发依赖**: 使用 `[dev-packages]` 区分开发和生产依赖
4. **使用 pipenv run**: 在脚本中使用 `pipenv run` 确保使用正确的虚拟环境
5. **锁定 Python 版本**: 在 `Pipfile` 中指定 `python_version`

---

## 🔄 从其他工具迁移

### 从 requirements.txt 迁移

```bash
# 安装现有依赖
pipenv install -r requirements.txt

# 生成 Pipfile
# Pipenv 会自动创建 Pipfile 和 Pipfile.lock
```

### 从 virtualenv 迁移

```bash
# 1. 导出当前环境依赖
pip freeze > requirements.txt

# 2. 使用 Pipenv 安装
pipenv install -r requirements.txt

# 3. 删除旧的虚拟环境
rm -rf venv  # 或 rmdir /s venv (Windows)
```

---

## 🔗 相关文档

- **venv 使用指南**: `10、venv使用指南.md`
- **pyenv 使用指南**: `12、pyenv使用指南.md`
- **Pipenv 官方文档**: https://pipenv.pypa.io/
- **Pipfile 规范**: https://github.com/pypa/pipfile
