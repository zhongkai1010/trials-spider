# venv 使用指南

## 📋 概述

`venv` 是 Python 3.3+ 内置的虚拟环境管理工具，用于创建独立的 Python 环境，避免不同项目之间的依赖冲突。

**优势**:

- Python 内置，无需额外安装
- 轻量级，创建速度快
- 跨平台支持（Windows/Linux/macOS）

---

## 🚀 快速开始

### 1. 创建虚拟环境

```bash
# 在项目根目录下创建虚拟环境
python -m venv venv

# 或者指定 Python 版本
python3.11 -m venv venv

# 指定虚拟环境名称
python -m venv myenv
```

### 2. 激活虚拟环境

**Windows (PowerShell)**:

```powershell
.\venv\Scripts\Activate.ps1
```

**Windows (CMD)**:

```cmd
venv\Scripts\activate.bat
```

**Linux/macOS**:

```bash
source venv/bin/activate
```

激活成功后，命令行提示符前会显示 `(venv)` 标识。

### 3. 停用虚拟环境

```bash
deactivate
```

---

## 📦 包管理

### 安装包

```bash
# 激活虚拟环境后
pip install package_name

# 安装指定版本
pip install package_name==1.2.3

# 从 requirements.txt 安装
pip install -r requirements.txt
```

### 导出依赖

```bash
# 生成 requirements.txt
pip freeze > requirements.txt

# 只导出项目直接依赖（需要 pip-tools）
pip-compile requirements.in
```

### 卸载包

```bash
pip uninstall package_name
```

### 查看已安装包

```bash
pip list
pip show package_name
```

---

## 🔧 常用操作

### 升级 pip

```bash
python -m pip install --upgrade pip
```

### 复制虚拟环境

```bash
# 方法1: 使用 requirements.txt
# 在新位置创建虚拟环境
python -m venv new_venv
new_venv\Scripts\activate  # Windows
pip install -r requirements.txt

# 方法2: 使用 --copies 选项（复制系统 Python）
python -m venv --copies venv
```

### 删除虚拟环境

直接删除虚拟环境目录即可：

```bash
# Windows
rmdir /s venv

# Linux/macOS
rm -rf venv
```

---

## ⚙️ 高级配置

### 创建时指定选项

```bash
# 不包含 pip（最小化安装）
python -m venv --without-pip venv

# 包含系统站点包（不推荐）
python -m venv --system-site-packages venv

# 使用符号链接而非复制（Linux/macOS）
python -m venv --symlinks venv
```

### 指定 Python 解释器

```bash
# 使用特定 Python 版本
C:\Python311\python.exe -m venv venv

# 或使用 py launcher (Windows)
py -3.11 -m venv venv
```

---

## 📝 项目集成示例

### 典型工作流程

```bash
# 1. 创建虚拟环境
python -m venv venv

# 2. 激活虚拟环境
.\venv\Scripts\Activate.ps1  # Windows PowerShell

# 3. 升级 pip
python -m pip install --upgrade pip

# 4. 安装项目依赖
pip install -r requirements.txt

# 5. 开发项目...

# 6. 导出依赖（如有新增）
pip freeze > requirements.txt

# 7. 停用虚拟环境
deactivate
```

### 在脚本中使用

**Windows 批处理脚本示例**:

```batch
@echo off
call venv\Scripts\activate.bat
python main.py
deactivate
```

**PowerShell 脚本示例**:

```powershell
& .\venv\Scripts\Activate.ps1
python main.py
deactivate
```

**Linux/macOS Shell 脚本示例**:

```bash
#!/bin/bash
source venv/bin/activate
python main.py
deactivate
```

---

## 🔍 常见问题

### 1. PowerShell 执行策略限制

**问题**: Windows PowerShell 提示"无法加载文件，因为在此系统上禁止运行脚本"

**解决方案**:

```powershell
# 临时允许（当前会话）
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process

# 永久允许（需要管理员权限）
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### 2. 虚拟环境未激活

**问题**: 安装的包在系统 Python 中而不是虚拟环境中

**解决方案**: 确保激活虚拟环境，命令行提示符前应显示 `(venv)`

### 3. 虚拟环境位置

**问题**: 虚拟环境应该放在哪里？

**建议**:

- 放在项目根目录下（推荐）
- 或放在统一的虚拟环境目录（如 `~/.virtualenvs/`）

### 4. 多 Python 版本管理

**问题**: 需要管理多个 Python 版本

**解决方案**: 结合使用 `pyenv`（见 `12、pyenv使用指南.md`）

---

## 📌 最佳实践

1. **每个项目独立虚拟环境**: 避免依赖冲突
2. **将 venv 目录加入 .gitignore**: 不要提交虚拟环境到版本控制
3. **使用 requirements.txt**: 记录项目依赖，便于复现环境
4. **定期更新依赖**: 使用 `pip list --outdated` 检查过期包
5. **激活检查**: 运行脚本前确认虚拟环境已激活

---

## 🔗 相关文档

- **Pipenv 使用指南**: `11、Pipenv使用指南.md`
- **pyenv 使用指南**: `12、pyenv使用指南.md`
- **Python 官方文档**: https://docs.python.org/3/library/venv.html
