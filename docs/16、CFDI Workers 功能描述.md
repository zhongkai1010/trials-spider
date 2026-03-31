# CFDI Workers 功能描述

## 目录

- [概述](#概述)
- [Workers 详细说明](#workers-详细说明)
  - [1. scraper（数据抓取）](#1-scraper数据抓取)
  - [2. unregister（注销记录检测）](#2-unregister注销记录检测)
  - [3. download（数据下载）](#3-download数据下载)
  - [4. update（数据更新）](#4-update数据更新)
  - [5. erratum（文件名勘误）](#5-erratum文件名勘误)
  - [6. parser（数据解析）](#6-parser数据解析)
  - [7. address（地址解析）](#7-address地址解析)
  - [8. province（省份补全）](#8-province省份补全)
  - [9. geocoder（地理编码补全）](#9-geocoder地理编码补全)
  - [10. investigator（研究者数据同步）](#10-investigator研究者数据同步)
  - [11. inspection（监督检查数据同步）](#11-inspection监督检查数据同步)
  - [12. archive（数据归档）](#12-archive数据归档)
  - [13. change（机构变更比较）](#13-change机构变更比较)
  - [14. merge（文件合并）](#14-merge文件合并)
- [工作流程建议](#工作流程建议)
- [配置说明](#配置说明)
- [注意事项](#注意事项)

---

## 概述

CFDI（药物和医疗器械临床试验机构备案系统）数据采集系统包含 14 个独立的 Worker 模块，每个模块负责特定的数据处理任务。这些 Workers 协同工作，完成从数据抓取、下载、解析到归档的完整数据采集流程。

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

### 4. update（数据更新）

**功能**：更新已有机构数据的详情页面 HTML 文件。

**处理逻辑**：

1. **步骤4：执行药物数据更新**
   - 查询 `cfdi_institutions` 表，筛选出 `is_update=0 & is_deleted=0 & registration_number LIKE '%药临床机构备%'` 的数据
   - 按 `registration_number` 升序排列
   - 限制最大页数（通过 `max_page_count` 配置）
   - 多线程并发下载，逐条通过记录中的 `companyId` 调用 `https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do` 下载文件
   - 文件保存到下载文件目录，文件名为 `{备案号}.html`
   - 下载成功后，更新单条记录的 `is_update=1`
2. **步骤5：执行医疗器械数据更新**
   - 查询 `cfdi_institutions` 表，筛选出 `is_update=0 & is_deleted=0 & registration_number LIKE '%械临机构备%'` 的数据
   - 按 `registration_number` 升序排列
   - 限制最大页数（通过 `max_page_count` 配置）
   - 多线程并发下载，逐条通过记录中的 `companyId` 调用 `https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do` 下载文件
   - 文件保存到下载文件目录，文件名为 `{备案号}.html`
   - 下载成功后，更新单条记录的 `is_update=1`

**并发方式**：支持多线程并发下载（可配置线程数）

**配置项**（`config.ini [update]`）：

- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：5）
- `download_path`：下载文件保存路径
- `timeout`：请求超时时间（秒，默认：240）
- `max_page_count`：最大页数（每次执行最多处理的页数，默认：500）
- `log_filename`：日志文件名

**与 download 的区别**：

- **download**：处理 `is_download=0` 的记录，下载后设置 `is_download=1`（首次下载）
- **update**：处理 `is_update=0 & is_deleted=0` 的记录，下载后设置 `is_update=1`（更新已有数据），分为药物和医疗器械两个部分处理

**说明**：此 worker 用于定期更新已有机构的数据，确保数据的最新性。分为药物和医疗器械两个部分，分别处理对应的备案号。

---

### 5. erratum（文件名勘误）

**功能**：校正 HTML 文件名与备案号的一致性。

**处理逻辑**：

1. **步骤1：加载配置**（处理目录、临时目录）
2. **步骤2：处理目录**（统计文件总数）
3. **步骤3：执行勘误任务**
   - 获取处理目录下所有的 HTML 文件（直接处理 `process_dir` 目录下的文件，不遍历子目录）
   - 解析每个 HTML 文件，提取备案号
   - 验证文件名（不含 `.html` 后缀）是否与备案号匹配
   - **不匹配**：将文件移至临时目录，重命名为 `{备案号}.html`，处理完成后移回原目录
   - 记录重命名日志（文件名和解析出的备案号）
4. **步骤4：结果汇总**

**并发方式**：单线程顺序处理

**配置项**（`config.ini [erratum]`）：

- `name`：任务名称
- `enabled`：是否启用
- `process_dir`：处理目录（直接处理此目录下的 HTML 文件）
- `temp_dir`：临时目录（勘误过程中暂存待重命名文件）
- `log_filename`：日志文件名

**优化特性**：

- 使用临时目录避免文件名冲突
- 记录详细的重命名日志（文件名和备案号）

---

### 6. parser（数据解析）

**功能**：解析 HTML 文件并更新数据库。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
2. **步骤2：数据库初始化**
3. **步骤3：读取待解析文件**
   - 获取 HTML 文件目录中所有的 HTML 文件
   - 根据 `.ignore` 文件过滤掉已解析的文件（如果配置了 `ignore_file`）
4. **步骤4：分解任务**（按线程数分配任务）
5. **步骤5：并发执行解析任务**
   - 解析每个 HTML 文件，提取结构化数据：
     - 机构名称（`institution_name`）
     - 机构级别（`institution_level`）
     - 地址（`address`）
     - 其他地址（`other_address`）
     - 联系人（`contact_person`）
     - 联系方式（`contact_info`）
     - 首次备案时间（`first_registration_time`）
     - 备案时间（`registration_time`）
     - 备案状态（`registration_status`）
     - 已备案专业及主要研究者（`registered_specialty_and_principal_investigator`，JSON 格式，保存到字段但不同步明细表）
     - 监督检查信息（`supervision_inspection_info`，JSON 格式，保存到字段但不同步明细表）
   - 更新 `cfdi_institutions` 表对应记录（只更新解析字段，不更新 `is_manual`、`is_update`）
   - 设置 `is_parsed=1` 标记数据已解析
   - 记录成功解析的文件名
6. **步骤6：将所有成功解析的文件名写入 .ignore 文件**
   - 读取现有的 `.ignore` 文件（如果存在）
   - 合并新解析的文件名
   - 去重并排序后写回 `.ignore` 文件
7. **步骤7：结果汇总和统计**

**并发方式**：支持多线程并发解析（默认使用 CPU 核心数）

**配置项**（`config.ini [parser]`）：

- `name`：任务名称
- `enabled`：是否启用
- `html_dir`：HTML 文件目录（下载的 HTML 文件存放路径）
- `ignore_file`：过滤文件路径（已解析文件列表，用于跳过已解析的文件，默认：`D:\projects\trials-spider\data\cfdi\.ignore`）
- `thread_count`：线程数（None 表示自动设置为 CPU 核心数）
- `log_filename`：日志文件名

**优化特性**：

- 使用 `.ignore` 文件记录已解析的文件，支持断点续传
- 只更新解析字段，不更新 `is_manual`、`is_update` 字段
- 保存 `registered_specialty_and_principal_investigator` 和 `supervision_inspection_info` 到字段，但不同步明细表
- 设置 `is_parsed=1` 标记数据已解析

---

### 7. address（地址解析）

**功能**：解析地址字段并补全省市区信息。

**处理逻辑**：

1. 获取所有 `is_parsed=1 & is_deleted=0 & is_manual=0` 的记录（只处理已解析的记录）
2. 对每条记录的 `address` 字段进行地址解析，提取省、市、区信息
3. 更新 `cfdi_institutions` 表的 `province`、`city`、`district` 字段

**并发方式**：支持多线程并发处理（可配置线程数）

**配置项**（`config.ini [address]`）：

- `name`：任务名称
- `enabled`：是否启用
- `thread_count`：并发线程数（默认：4）
- `log_filename`：日志文件名

**说明**：

- 此 worker 使用基础的地址解析规则，适用于标准格式的地址字符串
- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成

---

### 8. province（省份补全）

**功能**：通过多种方式补全省市区信息。

**处理逻辑**：

1. 获取所有 `is_parsed=1 & is_deleted=0 & is_manual=0` 的记录（只处理已解析的记录）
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

**说明**：

- 此 worker 通过多种策略尝试补全省市区信息，适用于地址信息不完整的情况
- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成

---

### 9. geocoder（地理编码补全）

**功能**：通过腾讯地图 API 补全省市区信息。

**处理逻辑**：

1. 获取所有 `is_parsed=1 & is_deleted=0 & is_manual=0` 且省市区有空值的记录（只处理已解析的记录）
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
- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成

---

### 10. investigator（研究者数据同步）

**功能**：解析并同步研究者数据到明细表。

**处理逻辑**：

1. 获取所有 `is_parsed=1` 的记录（只处理已解析的记录）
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
- `specialty_name`：专业名称
- `principal_investigator`：主要研究者
- `title`：职称
- `registration_time`：专业备案时间

**说明**：

- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成
- 从 `registered_specialty_and_principal_investigator` 字段中解析并同步到明细表

---

### 11. inspection（监督检查数据同步）

**功能**：解析并同步监督检查数据到明细表。

**处理逻辑**：

1. 获取所有 `is_parsed=1` 的记录（只处理已解析的记录）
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
- `inspection_category`：检查类别
- `inspection_result`：监督检查结果
- `handling_status`：处理情况

**说明**：

- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成
- 从 `supervision_inspection_info` 字段中解析并同步到明细表

---

### 12. archive（数据归档）

**功能**：归档已处理的数据文件。

**处理逻辑**：

1. **步骤1：加载配置和初始化**（数据库路径、下载文件目录、比较目录）
2. **步骤2：数据库初始化**
3. **步骤3：检查未更新记录数**
   - 获取 `is_update=0 & is_deleted=0` 的总记录数
   - 如果记录数大于 0，跳过归档
4. **步骤4：创建日期子文件夹**
   - 在比较目录中创建一个以当前日期命名的子文件夹（格式：`YYYYMMDD`）
5. **步骤5：迁移文件**
   - 把下载文件目录中所有 HTML 文件都迁移到日期子目录中
   - 删除下载文件目录下所有其他文件（清理目录）
6. **步骤6：重置所有记录的 is_update=0 和 is_parsed=0**
   - 重置所有未删除记录的 `is_update=0` 和 `is_parsed=0`（为下一轮处理做准备）
7. **步骤7：结果汇总和统计**

**并发方式**：单线程顺序处理

**配置项**（`config.ini [archive]`）：

- `name`：任务名称
- `enabled`：是否启用
- `download_path`：下载文件目录（需要归档的源文件目录）
- `compare_path`：比较目录（归档文件的目标目录，会在其中创建子文件夹，默认：`D:\药物和医疗器械临床试验机构备案系统`）
- `log_filename`：日志文件名

**说明**：

- 只有当所有记录都已处理完成（`is_update=0 & is_deleted=0` 的记录数为 0）时才会执行归档
- 归档后会重置所有未删除记录的 `is_update=0` 和 `is_parsed=0`，为下一轮数据更新和解析做准备
- 迁移文件后会删除下载文件目录下的所有其他文件，确保目录被清空

---

### 13. change（机构变更比较）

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

### 14. merge（文件合并）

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
3. download     → 下载详情页面（首次下载）
4. update       → 更新已有数据（定期更新）
5. erratum      → 校正文件名
6. parser       → 解析数据
7. address      → 地址解析
8. province     → 省份补全
9. geocoder     → 地理编码补全（可选）
10. investigator → 研究者数据同步
11. inspection  → 监督检查数据同步
12. archive     → 数据归档
13. change      → 变更比较（可选）
14. merge       → 文件合并（可选）
```

### 数据更新流程

当需要更新已有数据时，可以跳过 `scraper` 和 `unregister`，使用 `update` 进行更新：

```
1. update       → 下载更新的详情页面（筛选 is_update=0 & is_deleted=0 的记录）
2. parser       → 解析更新的数据
3. address      → 地址解析
4. province     → 省份补全
5. geocoder     → 地理编码补全（可选）
6. investigator → 研究者数据同步
7. inspection   → 监督检查数据同步
8. archive      → 数据归档（当所有记录处理完成后）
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
- `is_parsed`：是否已解析（0=未解析，1=已解析）

### 2. 执行顺序

- 必须按照标准流程顺序执行，确保数据状态正确
- `parser` 执行后会设置 `is_parsed=1`（不更新 `is_update`）
- `address`、`province`、`geocoder` 只处理 `is_parsed=1` 的记录（确保数据已解析）
- `investigator`、`inspection` 只处理 `is_parsed=1` 的记录（确保数据已解析）
- `archive` 归档后会重置所有未删除记录的 `is_update=0` 和 `is_parsed=0`

### 3. 并发控制

- 多线程 workers 需要根据机器性能调整线程数
- `geocoder` 使用单线程避免 API 限流
- 数据库使用 WAL 模式支持并发读写

### 4. 文件管理

- 下载文件目录和解析文件目录可以相同或不同
- `parser` worker 使用 `.ignore` 文件记录已解析的文件，支持断点续传
- `archive` worker 归档后会删除下载文件目录下的所有其他文件，确保目录被清空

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
- **2026-01-27**：补充 update（数据更新）worker 的功能描述，更新总数为 14 个 workers
- **2026-01-27**：更新所有 workers 的功能描述，反映最新改动：
  - **update**：分为药物和医疗器械两个部分处理，添加 `max_page_count` 配置
  - **erratum**：移除子目录逻辑，直接处理 `process_dir` 目录下的文件，移除 `processed_dirs_file` 配置
  - **parser**：移除 `save_dir` 和 `delete_file` 配置，添加 `ignore_file` 配置，只更新解析字段和 `is_parsed=1`，不同步明细表
  - **address**：添加 `is_parsed=1` 条件
  - **province**：添加 `is_parsed=1` 条件
  - **geocoder**：添加 `is_parsed=1` 条件
  - **investigator**：添加 `is_parsed=1` 条件
  - **inspection**：添加 `is_parsed=1` 条件
  - **archive**：完善归档逻辑，添加删除其他文件步骤，重置 `is_update` 和 `is_parsed` 为 0，过滤已删除记录

---

## 相关文档

- [数据库表结构说明-cfdi_institutions](./14、数据库表结构说明-cfdi_institutions.md)
- [项目安装与运行指南](./15、项目安装与运行指南.md)
