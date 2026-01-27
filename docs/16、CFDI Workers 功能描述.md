# CFDI Workers 功能描述

## 目录

- [概述](#概述)
- [Workers 详细说明](#workers-详细说明)
  - [1. scraper（数据抓取）](#1-scraper数据抓取)
  - [2. unregister（注销记录检测）](#2-unregister注销记录检测)
  - [3. download（数据下载）](#3-download数据下载)
  - [4. erratum（文件名勘误）](#4-erratum文件名勘误)
  - [5. parser（数据解析）](#5-parser数据解析)
  - [6. address（地址解析）](#6-address地址解析)
  - [7. province（省份补全）](#7-province省份补全)
  - [8. geocoder（地理编码补全）](#8-geocoder地理编码补全)
  - [9. investigator（研究者数据同步）](#9-investigator研究者数据同步)
  - [10. inspection（监督检查数据同步）](#10-inspection监督检查数据同步)
  - [11. archive（数据归档）](#11-archive数据归档)
  - [12. change（机构变更比较）](#12-change机构变更比较)
  - [13. merge（文件合并）](#13-merge文件合并)
- [工作流程建议](#工作流程建议)
- [配置说明](#配置说明)
- [注意事项](#注意事项)

---

## 概述

CFDI（药物和医疗器械临床试验机构备案系统）数据采集系统包含 13 个独立的 Worker 模块，每个模块负责特定的数据处理任务。这些 Workers 协同工作，完成从数据抓取、下载、解析到归档的完整数据采集流程。

**API 接口地址**：`https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do`

**主要数据表**：
- `cfdi_institutions`：机构备案主表
- `cfdi_investigators`：研究者明细表
- `cfdi_inspections`：监督检查明细表
- `cfdi_institution_changes`：机构变更记录表

---

## Workers 详细说明

### 1. scraper（数据抓取）

**功能**：从 API 获取药品和器械列表数据，判断备案号是否存在，不存在则新增记录。

**处理逻辑**：
1. 通过 `https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do` 接口获取药品和器械列表数据
2. 分别调用：
   - 药物接口：`method=handle06`
   - 医疗器械接口：`method=handle05`
3. 遍历列表数据，判断备案号（`recordNo`）是否在 `cfdi_institutions` 表中存在
4. **不存在**：新增 `cfdi_institutions` 表数据，同时标记 `is_download=0`
5. **存在**：跳过（不重复插入）

**并发方式**：单线程顺序处理

**配置项**（`config.ini [scraper]`）：
- `name`：任务名称
- `enabled`：是否启用
- `log_filename`：日志文件名

**相关配置**：
- `[api]`：API 请求配置（base_url、timeout、retry_count 等）
- `[drug]`：药物数据抓取配置（start_page、page_size）
- `[medical_device]`：医疗器械数据抓取配置（start_page、page_size）

---

### 2. unregister（注销记录检测）

**功能**：检测并标记已注销的机构记录。

**处理逻辑**：
1. 通过 `https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do` 接口获取药品和器械列表数据
2. 分别请求药物接口（`method=handle06`）和医疗器械接口（`method=handle05`），汇总所有备案号
3. 取出 `cfdi_institutions` 表中所有备案号数据
4. 进行比对：如果表中的备案号不在 API 返回的列表数据中，则标记 `is_deleted=1`

**并发方式**：单线程顺序处理

**配置项**（`config.ini [unregister]`）：
- `name`：任务名称
- `enabled`：是否启用
- `log_filename`：日志文件名
- `page_size`：每页数量（默认值，会从 `[drug]` 和 `[medical_device]` 读取）

---

### 3. download（数据下载）

**功能**：下载机构备案详情页面 HTML 文件。

**处理逻辑**：
1. 获取 `cfdi_institutions` 表中 `is_download=0` 的所有记录
2. 按 `registration_number` 升序排序
3. 遍历所有记录，逐条通过记录中的 `companyId` 调用 `https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do` 下载文件
4. 文件保存到下载文件目录，文件名为 `{备案号}.html`
5. 下载成功后，更新单条记录的 `is_download=1`

**并发方式**：支持多线程并发下载（可配置线程数）

**配置项**（`config.ini [download]`）：
- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：5）
- `download_path`：下载文件保存路径
- `timeout`：请求超时时间（秒，默认：240）
- `max_download_count`：最大下载数量（默认：500）
- `log_filename`：日志文件名

**优化特性**：
- 支持限制每次执行的最大下载数量
- 下载完成后自动检查并重置 `is_download` 标志（如果未下载记录数为 0）

---

### 4. erratum（文件名勘误）

**功能**：校正 HTML 文件名与备案号的一致性。

**处理逻辑**：
1. 获取下载文件目录中所有的 HTML 文件（支持遍历所有子目录）
2. 解析每个 HTML 文件，提取备案号
3. 验证文件名（不含 `.html` 后缀）是否与备案号匹配
4. **不匹配**：将文件移至临时目录，重命名为 `{备案号}.html`，处理完成后移回原目录

**并发方式**：单线程顺序处理

**配置项**（`config.ini [erratum]`）：
- `name`：任务名称
- `enabled`：是否启用
- `process_dir`：处理目录（根目录，下含多个子目录）
- `temp_dir`：临时目录（勘误过程中暂存待重命名文件）
- `processed_dirs_file`：已执行目录记录文件（用于跳过已处理的子目录）
- `log_filename`：日志文件名

**优化特性**：
- 支持跳过已处理的子目录（通过 `processed_dirs_file` 记录）
- 使用临时目录避免文件名冲突

---

### 5. parser（数据解析）

**功能**：解析 HTML 文件并更新数据库。

**处理逻辑**：
1. 获取下载文件目录中所有的 HTML 文件
2. 解析每个 HTML 文件，提取结构化数据：
   - 机构名称（`institution_name`）
   - 机构级别（`institution_level`）
   - 地址（`address`）
   - 其他地址（`other_address`）
   - 联系人（`contact_person`）
   - 联系方式（`contact_info`）
   - 首次备案时间（`first_registration_time`）
   - 备案时间（`registration_time`）
   - 备案状态（`registration_status`）
   - 已备案专业及主要研究者（`registered_specialty_and_principal_investigator`，JSON 格式）
   - 监督检查信息（`supervision_inspection_info`，JSON 格式）
3. 更新 `cfdi_institutions` 表对应记录
4. 如果地址有变化，自动重置 `is_manual=0`（触发后续地址解析流程）
5. **可选**：解析后删除源文件（需配置 `save_dir` 备份目录）

**并发方式**：支持多线程并发解析（默认使用 CPU 核心数）

**配置项**（`config.ini [parser]`）：
- `name`：任务名称
- `enabled`：是否启用
- `html_dir`：HTML 文件目录（下载的 HTML 文件存放路径）
- `save_dir`：公共库文件目录（解析后的文件保存路径，可选）
- `delete_file`：是否删除解析后的 HTML 文件（默认：True）
- `thread_count`：线程数（None 表示自动设置为 CPU 核心数）
- `log_filename`：日志文件名

**优化特性**：
- 支持解析后备份到公共库目录
- 可选择删除源文件以节省空间
- 地址变化时自动触发后续解析流程

---

### 6. address（地址解析）

**功能**：解析地址字段并补全省市区信息。

**处理逻辑**：
1. 获取所有 `is_update=1 & is_deleted=0 & is_manual=0` 的记录
2. 对每条记录的 `address` 字段进行地址解析，提取省、市、区信息
3. 更新 `cfdi_institutions` 表的 `province`、`city`、`district` 字段

**并发方式**：支持多线程并发处理（可配置线程数）

**配置项**（`config.ini [address]`）：
- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：4）
- `log_filename`：日志文件名

**说明**：此 worker 使用基础的地址解析规则，适用于标准格式的地址字符串。

---

### 7. province（省份补全）

**功能**：通过多种方式补全省市区信息。

**处理逻辑**：
1. 获取所有 `is_update=1 & is_deleted=0 & is_manual=0` 的记录
2. 依次尝试以下方式解析省市区：
   - **方式1**：使用 `institution_name + other_address` 解析
   - **方式2**：使用 `institution_name + address` 解析
   - **方式3**：从 `map_areas` 表查询（根据地址中的"市"关键字匹配）
3. 更新 `cfdi_institutions` 表的省市区字段

**并发方式**：支持多线程并发处理（可配置线程数）

**配置项**（`config.ini [province]`）：
- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：4）
- `log_filename`：日志文件名

**说明**：此 worker 通过多种策略尝试补全省市区信息，适用于地址信息不完整的情况。

---

### 8. geocoder（地理编码补全）

**功能**：通过腾讯地图 API 补全省市区信息。

**处理逻辑**：
1. 获取所有 `is_update=1 & is_deleted=0 & is_manual=0` 且省市区有空值的记录
2. 调用腾讯地图地理编码 API（`https://apis.map.qq.com/ws/geocoder/v1/`），根据地址解析省市区
3. 更新 `cfdi_institutions` 表的省市区字段，并标记 `is_manual=1`（表示已手动更新）

**并发方式**：单线程顺序处理（避免 API 限流）

**配置项**（`config.ini [geocoder]`）：
- `name`：任务名称
- `enabled`：是否启用
- `request_delay`：请求延迟（秒，默认：0.1）
- `log_filename`：日志文件名

**说明**：
- 此 worker 作为最后的手段，用于补全无法通过其他方式解析的地址
- 需要腾讯地图 API Key（代码中已配置）
- 为避免 API 限流，使用单线程并配置请求延迟

---

### 9. investigator（研究者数据同步）

**功能**：解析并同步研究者数据到明细表。

**处理逻辑**：
1. 获取所有 `is_update=1` 的记录
2. 解析每条记录的 `registered_specialty_and_principal_investigator` 字段（JSON 格式）
3. 将解析出的研究者信息写入 `cfdi_investigators` 表

**并发方式**：支持多线程并发处理（可配置线程数）

**配置项**（`config.ini [investigator]`）：
- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：3）
- `log_filename`：日志文件名

**数据表**：`cfdi_investigators`
- `registration_number`：备案号
- `institution_name`：机构名称
- `specialty`：专业
- `principal_investigator`：主要研究者

---

### 10. inspection（监督检查数据同步）

**功能**：解析并同步监督检查数据到明细表。

**处理逻辑**：
1. 获取所有 `is_update=1` 的记录
2. 解析每条记录的 `supervision_inspection_info` 字段（JSON 格式）
3. 将解析出的监督检查信息写入 `cfdi_inspections` 表

**并发方式**：支持多线程并发处理（可配置线程数）

**配置项**（`config.ini [inspection]`）：
- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：3）
- `log_filename`：日志文件名

**数据表**：`cfdi_inspections`
- `registration_number`：备案号
- `institution_name`：机构名称
- `inspection_date`：检查日期
- `inspection_result`：检查结果
- `inspection_details`：检查详情

---

### 11. archive（数据归档）

**功能**：归档已处理的数据文件。

**处理逻辑**：
1. 获取 `is_update=0` 的总记录数
2. 如果总记录数等于 0（表示所有记录都已处理完成）：
   - 在比较目录中创建一个以当前日期命名的子文件夹（格式：`YYYYMMDD`）
   - 把下载文件目录中所有文件都迁移到该子目录中
   - 把所有数据的 `is_update` 重置为 `0`（为下一轮处理做准备）

**状态**：⚠️ **此 worker 在代码库中未找到，可能需要实现**

**预期配置项**（`config.ini [archive]`）：
- `name`：任务名称
- `enabled`：是否启用
- `download_path`：下载文件目录
- `compare_dir`：比较目录（归档目标目录）
- `log_filename`：日志文件名

---

### 12. change（机构变更比较）

**功能**：比较不同日期版本的机构数据差异。

**处理逻辑**：
1. 获取比较目录中所有按日期命名的子目录（格式：`YYYYMMDD`）
2. 按日期升序排序，相邻日期两两比较（如 `20260110` 与 `20260122`，`20260122` 与 `20260123`）
3. 对每个备案号，比较两个版本的 HTML 文件，提取关键字段差异：
   - 机构名称（`institution_name`）
   - 机构级别（`institution_level`）
   - 地址（`address`）
   - 其他地址（`other_address`）
   - 联系人（`contact_person`）
   - 联系方式（`contact_info`）
   - 首次备案时间（`first_registration_time`）
   - 备案时间（`registration_time`）
   - 备案状态（`registration_status`）
   - 已备案专业及主要研究者（`registered_specialty_and_principal_investigator`）
   - 监督检查信息（`supervision_inspection_info`）
4. 有差异则写入 `cfdi_institution_changes` 表（按 `registration_number`、`source_time`、`compare_time` upsert）

**并发方式**：单线程顺序处理

**配置项**（`config.ini [change]`）：
- `name`：任务名称
- `enabled`：是否启用
- `compare_dir`：比较目录（根目录，包含按日期命名的子目录）
- `compared_file`：已比较目录对记录文件（用于跳过已比较的目录对）
- `log_filename`：日志文件名

**优化特性**：
- 支持跳过已比较的目录对（通过 `compared_file` 记录）
- 只比较两边都存在的 HTML 文件（按备案号匹配）

**数据表**：`cfdi_institution_changes`
- `registration_number`：备案号
- `source_time`：源版本日期（如 `20260110`）
- `compare_time`：比较版本日期（如 `20260122`）
- `field_name`：变更字段名
- `old_value`：旧值
- `new_value`：新值

---

### 13. merge（文件合并）

**功能**：合并多个子目录中的 HTML 文件到目标目录。

**处理逻辑**：
1. 获取比较目录中所有子目录的 HTML 文件
2. 按子目录名称（日期）升序排序
3. 逐个文件夹处理，每个文件夹内的文件按文件名降序排列（先复制旧文件）
4. 将所有 HTML 文件复制到目标目录（如果目标文件已存在则跳过，保留已存在的文件）

**并发方式**：单线程顺序处理

**配置项**（`config.ini [merge]`）：
- `name`：任务名称
- `enabled`：是否启用
- `merge_dir`：合并目录（源目录，包含多个子文件夹）
- `target_dir`：目标目录（合并后的文件存储位置）
- `log_filename`：日志文件名

**说明**：
- 文件按文件名降序排列，先复制旧文件（文件名大的先复制）
- 如果目标文件已存在则跳过，保留已存在的文件

---

## 工作流程建议

### 标准数据采集流程

```
1. scraper      → 抓取新数据
2. unregister   → 检测注销记录
3. download     → 下载详情页面
4. erratum      → 校正文件名
5. parser       → 解析数据
6. address      → 地址解析
7. province     → 省份补全
8. geocoder     → 地理编码补全（可选）
9. investigator → 研究者数据同步
10. inspection  → 监督检查数据同步
11. archive     → 数据归档（待实现）
12. change      → 变更比较（可选）
13. merge       → 文件合并（可选）
```

### 数据更新流程

当需要更新已有数据时，可以跳过 `scraper` 和 `unregister`，直接从 `download` 开始：

```
1. download     → 下载更新的详情页面（筛选 is_update=0 的记录）
2. parser       → 解析更新的数据
3. address      → 地址解析
4. province     → 省份补全
5. geocoder     → 地理编码补全（可选）
6. investigator → 研究者数据同步
7. inspection   → 监督检查数据同步
```

### 文件整理流程

当需要整理和合并历史文件时：

```
1. erratum  → 校正文件名
2. change   → 变更比较（可选）
3. merge    → 文件合并（可选）
```

---

## 配置说明

### 通用配置

所有 workers 共享以下配置：

**`[log]`**：日志配置
- `level`：日志级别（DEBUG/INFO/WARNING/ERROR/CRITICAL）
- `log_dir`：日志文件目录
- `log_filename`：日志文件名（默认）
- `console`：是否输出到控制台
- `file`：是否输出到文件
- `encoding`：日志文件编码

**`[database]`**：数据库配置
- `database_path`：SQLite 数据库文件路径
- `create_if_not_exists`：数据库不存在时是否自动创建
- `use_wal_mode`：是否启用 WAL 模式
- `busy_timeout_ms`：数据库锁定等待超时（毫秒）

**`[api]`**：API 请求配置
- `base_url`：基础请求地址
- `retry_count`：重试次数
- `timeout`：请求超时时间（秒）
- `user_agent`：User-Agent
- `referer`：Referer
- `request_delay`：请求间隔（秒）

### Worker 特定配置

每个 worker 都有独立的配置节，详见各 worker 的配置项说明。

---

## 注意事项

### 1. 数据状态标志

- `is_download`：是否已下载（0=未下载，1=已下载）
- `is_update`：是否已更新（0=未更新，1=已更新）
- `is_deleted`：是否已删除（0=正常，1=已删除）
- `is_manual`：是否手动更新（0=自动，1=手动）

### 2. 执行顺序

- 必须按照标准流程顺序执行，确保数据状态正确
- `parser` 执行后会自动设置 `is_update=1`
- `address`、`province`、`geocoder` 只处理 `is_update=1` 的记录

### 3. 并发控制

- 多线程 workers 需要根据机器性能调整线程数
- `geocoder` 使用单线程避免 API 限流
- 数据库使用 WAL 模式支持并发读写

### 4. 文件管理

- 下载文件目录和解析文件目录可以相同或不同
- 建议配置 `save_dir` 备份目录，避免数据丢失
- `archive` worker 需要实现，用于归档已处理的数据

### 5. 错误处理

- 所有 workers 都有完善的错误处理和日志记录
- 失败记录不会阻塞后续处理
- 建议定期检查日志文件，及时处理错误

### 6. 性能优化

- 使用批量插入和更新减少数据库操作
- 合理配置线程数和最大下载数量
- 定期清理已处理的历史文件

---

## 更新日志

- **2026-01-27**：初始版本，完善所有 workers 的功能描述

---

## 相关文档

- [数据库表结构说明-cfdi_institutions](./14、数据库表结构说明-cfdi_institutions.md)
- [项目安装与运行指南](./15、项目安装与运行指南.md)
