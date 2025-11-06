# Windows 任务计划程序调用脚本说明

## 文件说明

### 1. `run_spider.bat` - 主脚本
通用的 spider 执行脚本，支持通过参数指定要执行的 spider，或不提供参数使用配置文件中的默认值。

### 2. `run_spider_ctr.bat` - CTR Spider 快速启动脚本
便捷脚本，直接执行 CTR spider，等同于 `run_spider.bat ctr`。

### 3. `run_spider_cde.bat` - CDE Spider 快速启动脚本
便捷脚本，直接执行 CDE spider，等同于 `run_spider.bat cde`。

## 使用方法

### 方式1: 使用便捷脚本（推荐）

```batch
REM 执行 CTR spider
scripts\run_spider_ctr.bat

REM 执行 CDE spider
scripts\run_spider_cde.bat
```

### 方式2: 使用主脚本并指定参数

```batch
REM 执行 CTR spider
scripts\run_spider.bat ctr

REM 执行 CDE spider
scripts\run_spider.bat cde
```

### 方式3: 使用配置文件中的默认值

```batch
REM 不提供参数，使用 spider_config.json 中的 default_spider 配置
scripts\run_spider.bat
```

## Windows 任务计划程序配置

### 方法1: 使用便捷脚本（最简单）

1. 打开"任务计划程序"
2. 创建基本任务或任务
3. 在"操作"选项卡中：
   - **操作**: 启动程序
   - **程序或脚本**: `D:\projects\python-examples\scripts\run_spider_ctr.bat`
   - **起始于**: `D:\projects\python-examples\scripts`
   - **添加参数**: (留空)

### 方法2: 使用主脚本（更灵活）

1. 打开"任务计划程序"
2. 创建基本任务或任务
3. 在"操作"选项卡中：
   - **操作**: 启动程序
   - **程序或脚本**: `D:\projects\python-examples\scripts\run_spider.bat`
   - **起始于**: `D:\projects\python-examples\scripts`
   - **添加参数**: `ctr` (或 `cde`，或留空使用配置文件默认值)

### 方法3: 直接调用 Python 脚本

1. 打开"任务计划程序"
2. 创建基本任务或任务
3. 在"操作"选项卡中：
   - **操作**: 启动程序
   - **程序或脚本**: `python`
   - **起始于**: `D:\projects\python-examples`
   - **添加参数**: `scripts\run_spider.py ctr`

## 配置说明

### 修改默认 Spider

编辑 `scripts/spider_config.json` 文件：

```json
{
  "default_spider": "ctr",
  "log_to_file": true,
  "log_filename": "spider_run.log"
}
```

将 `"default_spider"` 改为你想要的默认 spider 名称（`ctr` 或 `cde`）。

### 指定 Python 路径

如果系统中有多个 Python 版本，可以在 bat 脚本中设置 `PYTHON_PATH` 环境变量，或者在任务计划程序中设置环境变量：

- 变量名: `PYTHON_PATH`
- 变量值: `C:\Python39\python.exe` (根据实际路径修改)

## 日志文件位置

- 脚本执行日志: `scripts\logs\spider_run.log`
- Spider 模块日志: 根据各 spider 的 `config.ini` 配置，通常在 `spiders\{spider_name}\logs\` 目录下

## 注意事项

1. 确保 Python 已安装并添加到系统 PATH
2. 确保项目依赖已安装（运行 `pip install -r requirements.txt`）
3. 确保各 spider 的 `config.ini` 配置正确
4. 如果 Python 不在 PATH 中，可以在 bat 脚本中设置 `PYTHON_PATH` 环境变量

## 错误处理

- 脚本会检查 Python 是否可用
- 脚本会检查脚本文件是否存在
- 执行失败会返回非零退出码
- 所有错误信息会输出到控制台和日志文件

