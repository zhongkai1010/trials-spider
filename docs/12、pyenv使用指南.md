# pyenv 使用指南

## 📋 概述

`pyenv` 是 Python 版本管理工具，允许在同一系统上安装和切换多个 Python 版本，非常适合需要测试不同 Python 版本的项目。

**优势**:
- 轻松切换 Python 版本
- 支持全局和项目级别的版本设置
- 自动管理 Python 安装路径
- 支持虚拟环境集成

**注意**: pyenv 主要支持 Linux 和 macOS，Windows 需要使用 `pyenv-win`。

---

## 🚀 安装

### Windows (pyenv-win)

```powershell
# 使用 Git 克隆
git clone https://github.com/pyenv-win/pyenv-win.git $HOME\.pyenv

# 或使用 Chocolatey
choco install pyenv-win

# 配置环境变量（PowerShell）
[System.Environment]::SetEnvironmentVariable('PYENV',$env:USERPROFILE + "\.pyenv",[System.EnvironmentVariableTarget]::User)
[System.Environment]::SetEnvironmentVariable('PYENV_ROOT',$env:USERPROFILE + "\.pyenv",[System.EnvironmentVariableTarget]::User)
[System.Environment]::SetEnvironmentVariable('PYENV_HOME',$env:USERPROFILE + "\.pyenv",[System.EnvironmentVariableTarget]::User)
[System.Environment]::SetEnvironmentVariable('path', $env:USERPROFILE + "\.pyenv\bin;" + $env:USERPROFILE + "\.pyenv\shims;" + [System.Environment]::GetEnvironmentVariable('path', [System.EnvironmentVariableTarget]::User),[System.EnvironmentVariableTarget]::User)
```

### Linux

```bash
# 安装依赖
sudo apt-get update
sudo apt-get install -y make build-essential libssl-dev zlib1g-dev \
libbz2-dev libreadline-dev libsqlite3-dev wget curl llvm \
libncursesw5-dev xz-utils tk-dev libxml2-dev libxmlsec1-dev \
libffi-dev liblzma-dev

# 使用 pyenv-installer 安装
curl https://pyenv.run | bash

# 或手动安装
git clone https://github.com/pyenv/pyenv.git ~/.pyenv

# 配置 Shell（添加到 ~/.bashrc 或 ~/.zshrc）
echo 'export PYENV_ROOT="$HOME/.pyenv"' >> ~/.bashrc
echo 'command -v pyenv >/dev/null || export PATH="$PYENV_ROOT/bin:$PATH"' >> ~/.bashrc
echo 'eval "$(pyenv init -)"' >> ~/.bashrc

# 重新加载 Shell
exec $SHELL
```

### macOS

```bash
# 使用 Homebrew 安装
brew install pyenv

# 配置 Shell（添加到 ~/.zshrc 或 ~/.bash_profile）
echo 'export PYENV_ROOT="$HOME/.pyenv"' >> ~/.zshrc
echo 'command -v pyenv >/dev/null || export PATH="$PYENV_ROOT/bin:$PATH"' >> ~/.zshrc
echo 'eval "$(pyenv init -)"' >> ~/.zshrc

# 重新加载 Shell
exec $SHELL
```

### 验证安装

```bash
pyenv --version
```

---

## 🚀 快速开始

### 1. 查看可用 Python 版本

```bash
# 查看所有可用版本
pyenv install --list

# 查看已安装版本
pyenv versions
```

### 2. 安装 Python 版本

```bash
# 安装指定版本
pyenv install 3.11.5

# 安装最新稳定版
pyenv install 3.11:latest

# 安装开发版本
pyenv install 3.12-dev
```

### 3. 设置 Python 版本

```bash
# 全局设置（所有项目）
pyenv global 3.11.5

# 本地设置（当前项目）
pyenv local 3.11.5

# Shell 会话设置（临时）
pyenv shell 3.11.5
```

### 4. 查看当前版本

```bash
# 查看当前使用的版本
pyenv version

# 查看版本来源
pyenv version-name
pyenv version-file
```

---

## 📦 版本管理

### 优先级规则

pyenv 按以下优先级查找 Python 版本：

1. `PYENV_VERSION` 环境变量
2. `.python-version` 文件（当前目录及父目录）
3. `~/.pyenv/version` 文件（全局设置）

### 全局版本

```bash
# 设置全局默认版本
pyenv global 3.11.5

# 查看全局版本
pyenv global

# 取消全局设置
pyenv global --unset
```

### 本地版本（项目级别）

```bash
# 在当前目录设置 Python 版本
pyenv local 3.11.5

# 这会创建 .python-version 文件
cat .python-version  # 输出: 3.11.5

# 取消本地设置
pyenv local --unset
```

### Shell 版本（临时）

```bash
# 设置当前 Shell 会话的版本
pyenv shell 3.11.5

# 取消 Shell 设置
pyenv shell --unset
```

---

## 🔧 常用操作

### 卸载 Python 版本

```bash
# 卸载指定版本
pyenv uninstall 3.11.5
```

### 更新 pyenv

```bash
# Linux/macOS
cd ~/.pyenv
git pull

# Windows (pyenv-win)
cd %USERPROFILE%\.pyenv
git pull
```

### 重建 shims

```bash
# 重新生成 shims（在安装新版本后）
pyenv rehash
```

### 查看安装路径

```bash
# 查看 Python 安装路径
pyenv which python

# 查看 pip 安装路径
pyenv which pip
```

---

## 📝 项目集成示例

### 典型工作流程

```bash
# 1. 安装需要的 Python 版本
pyenv install 3.11.5

# 2. 在项目目录设置本地版本
cd your_project
pyenv local 3.11.5

# 3. 验证版本
python --version  # 应显示 Python 3.11.5

# 4. 创建虚拟环境（使用 venv 或 Pipenv）
python -m venv venv
# 或
pipenv install --python 3.11.5

# 5. 开发项目...
```

### 与 venv 结合使用

```bash
# 1. 设置项目 Python 版本
pyenv local 3.11.5

# 2. 创建虚拟环境
python -m venv venv

# 3. 激活虚拟环境
source venv/bin/activate  # Linux/macOS
.\venv\Scripts\Activate.ps1  # Windows PowerShell

# 4. 安装依赖
pip install -r requirements.txt
```

### 与 Pipenv 结合使用

```bash
# 1. 设置项目 Python 版本
pyenv local 3.11.5

# 2. 初始化 Pipenv（会自动使用 pyenv 设置的版本）
pipenv install

# 3. 或在 Pipfile 中指定版本
# [requires]
# python_version = "3.11"
```

### 多版本测试

```bash
# 测试不同 Python 版本
pyenv local 3.10.12
python test.py

pyenv local 3.11.5
python test.py

pyenv local 3.12.0
python test.py
```

---

## ⚙️ 高级配置

### 环境变量

```bash
# 设置 pyenv 根目录
export PYENV_ROOT="$HOME/.pyenv"

# 设置 Python 构建选项
export PYTHON_CONFIGURE_OPTS="--enable-shared"
export PYTHON_BUILD_HOMEBREW_OPENSSL_FORMULA=openssl@3
```

### 加速安装（使用镜像）

**Linux/macOS**: 创建 `~/.pyenv/cache` 目录，手动下载 Python 源码放入

**Windows**: pyenv-win 会自动使用镜像

### 编译选项

```bash
# 安装时指定编译选项
PYTHON_CONFIGURE_OPTS="--enable-optimizations" pyenv install 3.11.5

# 或设置环境变量
export PYTHON_CONFIGURE_OPTS="--enable-optimizations"
pyenv install 3.11.5
```

---

## 🔍 常见问题

### 1. 安装 Python 失败（Linux/macOS）

**问题**: 编译错误或缺少依赖

**解决方案**:
```bash
# 安装编译依赖
# Ubuntu/Debian
sudo apt-get install -y make build-essential libssl-dev zlib1g-dev \
libbz2-dev libreadline-dev libsqlite3-dev wget curl llvm \
libncursesw5-dev xz-utils tk-dev libxml2-dev libxmlsec1-dev \
libffi-dev liblzma-dev

# macOS
brew install openssl readline sqlite3 xz zlib
```

### 2. pyenv: command not found

**问题**: Shell 配置未生效

**解决方案**:
```bash
# 检查 Shell 配置文件
# Linux: ~/.bashrc 或 ~/.bash_profile
# macOS: ~/.zshrc 或 ~/.bash_profile

# 确保包含以下内容
export PYENV_ROOT="$HOME/.pyenv"
command -v pyenv >/dev/null || export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init -)"

# 重新加载 Shell
exec $SHELL
```

### 3. 版本切换不生效

**问题**: 切换版本后 `python --version` 仍显示旧版本

**解决方案**:
```bash
# 检查版本优先级
pyenv version

# 检查 PATH 环境变量
echo $PATH  # Linux/macOS
$env:PATH   # Windows PowerShell

# 确保 pyenv shims 在 PATH 最前面
```

### 4. Windows 上的问题

**问题**: pyenv-win 功能有限

**解决方案**: 
- 考虑使用 `py` launcher（Windows 内置）
- 或使用 WSL 运行 Linux 版本的 pyenv

### 5. 虚拟环境中的 Python 版本

**问题**: 虚拟环境创建后版本不对

**解决方案**:
```bash
# 确保在创建虚拟环境前设置正确的 pyenv 版本
pyenv local 3.11.5
python -m venv venv  # 会使用 pyenv 设置的版本
```

---

## 📌 最佳实践

1. **项目级别设置**: 使用 `pyenv local` 为每个项目设置 Python 版本
2. **提交 .python-version**: 将 `.python-version` 文件加入版本控制
3. **全局版本**: 设置一个稳定的全局默认版本
4. **定期更新**: 定期更新 pyenv 和 Python 版本
5. **结合虚拟环境**: pyenv 管理 Python 版本，venv/Pipenv 管理项目依赖

---

## 🔄 与其他工具配合

### pyenv + venv

```bash
pyenv local 3.11.5
python -m venv venv
source venv/bin/activate
```

### pyenv + Pipenv

```bash
pyenv local 3.11.5
pipenv install
pipenv shell
```

### pyenv + Poetry

```bash
pyenv local 3.11.5
poetry env use $(pyenv which python)
poetry install
```

---

## 🔗 相关文档

- **venv 使用指南**: `10、venv使用指南.md`
- **Pipenv 使用指南**: `11、Pipenv使用指南.md`
- **pyenv 官方文档**: https://github.com/pyenv/pyenv
- **pyenv-win 文档**: https://github.com/pyenv-win/pyenv-win

