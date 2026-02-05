# CDE Workers 功能描述

## 目录

- [概述](#概述)
- [Workers 详细说明](#workers-详细说明)
  - [1. scraper（数据抓取）](#1-scraper数据抓取)
  - [2. update（滚动更新）](#2-update滚动更新)
  - [3. erratum（文件名勘误）](#3-erratum文件名勘误)
  - [4. compare（数据比较）](#4-compare数据比较)
  - [5. parser（数据解析）](#5-parser数据解析)
  - [6. institution（机构数据提取）](#6-institution机构数据提取)
  - [7. investigator（研究者数据提取）](#7-investigator研究者数据提取)
  - [8. sponsor（申办方数据提取）](#8-sponsor申办方数据提取)
  - [9. archive（数据归档）](#9-archive数据归档)
  - [10. unregister（注销记录检测）](#10-unregister注销记录检测)
- [工作流程建议](#工作流程建议)
- [配置说明](#配置说明)
- [注意事项](#注意事项)

---

## 概述

CDE（药物临床试验登记与信息公示平台）数据采集系统包含 9 个独立的 Worker 模块，每个模块负责特定的数据处理任务。这些 Workers 协同工作，完成从数据抓取、更新、文件名勘误、比较、解析、提取到归档的完整数据采集流程。

**数据源地址**：

- 列表页：`http://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml`
- 详情页：`http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml`

**主要数据表**：

- `cde_trials`：试验项目主表
- `cde_trials_institutions`：参与机构明细表
- `cde_trials_investigators`：研究者明细表
- `cde_trials_sponsors`：申办方明细表
- `cde_trials_change_logs`：数据变更记录表
- `cde_trials_deletion_logs`：注销记录表

---

## Workers 详细说明

### 1. scraper（数据抓取）

**功能**：从 CDE 平台获取所有试验项目的详情页面 HTML 文件，确保获取最新试验数据。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取浏览器配置（headless、viewport、timeout 等）
   - 读取目标 URL、并发数、保存目录等配置
2. **步骤2：数据库初始化**（可选）
   - 初始化数据库连接和表结构
3. **步骤3：获取总页数**
   - 如果 `max_pages = -1`，动态访问列表页获取总页数
   - 如果 `max_pages > 0`，直接使用配置值
4. **步骤4：任务分配**
   - 根据总页数和并发数，将任务划分为多个范围
   - 每个任务负责处理一个页数范围
5. **步骤5：并发执行抓取任务**
   - 使用 Playwright 异步并发访问详情页
   - 将每个试验项目的详情页面 HTML 保存到下载目录
   - 文件命名规则：根据页面内容自动提取（通常为注册号）
6. **步骤6：结果汇总和统计**
   - 统计总处理页数、成功页数、失败页数
   - 计算成功率

**并发方式**：使用 `asyncio.gather` 实现异步并发抓取（可配置并发数）

**配置项**（`config.ini [scraper]`）：

- `name`：任务名称（默认：数据抓取）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `max_refresh_retries`：刷新页面最大重试次数（默认：5）
- `max_pages`：处理最大页数（-1 表示动态获取，默认：100）
- `thread_count`：并发数（默认：10）
- `save_dir`：HTML 保存目录

**相关配置**：

- `[browser]`：浏览器配置（headless、viewport_width、viewport_height、page_timeout 等）
- `[database]`：数据库配置（database_path、use_wal_mode 等）

**优化特性**：

- 支持动态获取总页数，适应数据变化
- 支持限制最大页数，便于测试和部分抓取
- 使用异步并发提高抓取效率
- 完善的错误处理和重试机制

---

### 2. update（滚动更新）

**功能**：按倒序从最旧的记录开始，分批获取并下载指定范围的试验数据，实现增量更新。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取目标 URL、并发数、保存目录、最大页数等配置
   - 读取更新状态配置文件，获取上次更新的最后记录位置（最后更新的个数）
   - 读取 `config.ini` 获取本次更新的最大记录数（获取最大个数）
2. **步骤2：数据库初始化**（可选）
   - 初始化数据库连接和表结构
3. **步骤3：初始化更新位置**
   - 如果最后更新的个数为空，访问列表页获取总记录数，并设置为最后更新的个数
4. **步骤4：计算更新范围**
   - 起始个数 = 最后更新的个数 - 获取最大个数
   - 结束个数 = 最后更新的个数
   - 如果起始个数 < 1，则起始个数设为 1，结束个数 = 最后更新的个数
   - **示例**：
     - 总记录 33381，最大个数 8000
     - 第一轮：起始 25381，结束 33381；完成后将 25380 写入配置文件
     - 第二轮：起始 17380，结束 25380
5. **步骤5：执行下载**
   - 根据计算出的起始个数和结束个数，使用多线程异步方式下载试验详情页面
   - 文件保存到下载目录
   - 下载完成后，更新配置文件中的最后更新位置

**并发方式**：使用 `asyncio.gather` 实现异步并发下载（可配置并发数）

**配置项**（`config.ini [update]`）：

- `name`：任务名称（默认：滚动更新）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `max_pages`：处理最大页数（-1 表示动态获取，默认：7000）
- `thread_count`：并发数（默认：10）
- `save_dir`：保存目录
- `target_url`：目标网址

**相关配置**：

- `[browser]`：浏览器配置
- `[database]`：数据库配置
- 更新状态配置文件：记录最后更新的位置

**与 scraper 的区别**：

- **scraper**：一次性抓取所有数据，从第 1 页开始到最后一页
- **update**：增量更新，从最旧的记录开始倒序处理，每次处理指定范围的数据

**说明**：此 worker 用于定期更新已有数据，避免重复下载，提高更新效率。

---

### 3. erratum（文件名勘误）

**功能**：修正下载文件的文件名，确保文件名与注册号一致。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取下载目录、日志文件名等配置
2. **步骤2：遍历下载目录**
   - 扫描下载目录中的所有 HTML 文件
   - 逐个读取并解析 HTML 文件
3. **步骤3：提取注册号**
   - 从每个 HTML 文件中提取试验注册号
   - 构建正确的文件名格式
4. **步骤4：重命名文件**
   - 将文件重命名为正确的注册号格式
   - 记录重命名操作日志
5. **步骤5：结果汇总**
   - 统计总文件数、成功重命名数、失败数

**并发方式**：单线程顺序处理

**配置项**（`config.ini [erratum]`）：

- `name`：任务名称
- `enabled`：是否启用
- `download_path`：下载文件目录
- `log_filename`：日志文件名

**说明**：

- 确保下载的 HTML 文件名与试验注册号一致
- 为后续的解析和比较操作做准备

---

### 4. compare（数据比较）

**功能**：比较下载目录中的 HTML 文件与数据库中的现有记录，记录变更信息到变更日志表。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取下载目录、数据库路径、线程数、批量大小等配置
2. **步骤2：确认下载完成**
   - 读取下载目录状态文件（默认：`status.json`）
   - 检查 `last_updated_count` 是否为 0（表示全部下载完成）
   - 如果不为 0，跳过比较
3. **步骤3：获取下载目录文件总数，按线程划分处理范围**
   - 扫描下载目录中的所有 `.html` 文件
   - 提取文件名（不含扩展名）和注册号
   - 根据线程数将文件划分到不同的处理范围
4. **步骤4：执行多线程数据比较任务**
   - 对每个文件范围执行以下操作：
     - 批量读取文件内容（每批 `file_batch_size` 个文件）
     - 解析 HTML 文件，提取试验数据
     - 从数据库中获取对应注册号的现有记录
     - 比较新数据与旧数据的差异
     - 如果有差异，构建变更日志记录
     - 达到 `db_batch_size` 时批量提交变更日志
5. **步骤5：结果汇总**
   - 统计处理总数、写入变更日志条数、失败数

**并发方式**：支持多线程并发比较（可配置线程数，默认：1）

**配置项**（`config.ini [compare]`）：

- `name`：任务名称（默认：数据对比）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `thread_count`：并发线程数（默认：1）
- `database_path`：数据库路径
- `download_dir`：下载文件目录（包含需要比较的 HTML 文件）
- `status_file`：状态文件名（默认：`status.json`，用于读取 `last_updated_count`）
- `db_batch_size`：数据库批量提交大小（默认：1000）
- `file_batch_size`：文件批量读取大小（默认：50）

**数据表**：`cde_trials_change_logs`

- 用于记录试验数据的变更信息
- 包含注册号、采集日期、新旧值对比等字段

**优化特性**：

- 仅在下载完成后执行比较（`last_updated_count == 0`）
- 批量读取文件，避免同时打开过多文件
- 批量提交数据库，提高写入效率
- 多线程并发处理，提高比较速度

---

### 5. parser（数据解析）

**功能**：解析下载目录中的 HTML 文件，提取试验数据并写入数据库。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取解析目录、数据库路径、线程数等配置
   - 读取过滤文件清单配置（已解析文件列表）
2. **步骤2：数据库初始化**
   - 初始化数据库连接和表结构
3. **步骤3：获取文件清单**
   - 扫描解析目录，获取所有 HTML 文件
   - 读取过滤文件清单（如果配置了 `ignore_file`），过滤掉已解析的文件
   - 根据配置的排序方式（sort_by、sort_order）对文件进行排序
4. **步骤4：任务分配**
   - 根据文件总数和线程数，将任务划分为多个范围
   - 每个任务负责处理一个文件范围
5. **步骤5：并发执行解析任务**
   - 解析每个 HTML 文件，提取结构化数据：
     - 注册号（`registration_number`）
     - 首次公开信息日期（`first_public_info_date`）
     - 药品名称（`drug_name`）
     - 试验状态（`trial_status`）
     - 参与机构信息（`participating_institutions_info`）
     - 研究者信息（`principal_investigator_info`）
     - 申办方信息（`applicant_name`、`contact_name` 等）
     - 以及其他所有字段
   - 更新 `cde_trials` 表对应记录（INSERT OR REPLACE）
   - 设置 `is_parsed=1` 标记数据已解析
   - 如果配置了 `delete_source_file=True`，解析成功后删除源文件
   - 如果配置了 `save_dir`，删除前先备份到该目录
6. **步骤6：更新过滤清单**
   - 将所有成功解析的文件名写入过滤文件清单（`.ignore` 文件）
   - 读取现有的过滤文件清单，合并新解析的文件名，去重并排序后写回
7. **步骤7：结果汇总和统计**
   - 统计总文件数、处理文件数、成功解析数、失败解析数
   - 计算解析成功率

**并发方式**：支持多线程并发解析（可配置线程数，默认：20）

**配置项**（`config.ini [parser]`）：

- `name`：任务名称（默认：数据解析）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `parser_dir`：HTML 解析目录（下载的 HTML 文件存放路径）
- `ignore_file`：过滤文件路径（已解析文件列表，用于跳过已解析的文件）
- `delete_source_file`：解析完成后是否删除源 HTML 文件（默认：True）
- `save_dir`：删除前备份目录（可选，仅当 delete_source_file 为 True 时有效）
- `sort_by`：文件排序方式（name/mtime/size/none，默认：name）
- `sort_order`：排序顺序（asc/desc，默认：asc）
- `thread_count`：并发线程数（默认：20）

**优化特性**：

- 使用过滤文件清单记录已解析的文件，支持断点续传
- 支持解析后删除源文件，节省存储空间
- 支持删除前备份，保留原始数据
- 支持文件排序，控制处理顺序
- 设置 `is_parsed=1` 标记数据已解析，供后续 worker 使用

---

### 4. institution（机构数据提取）

**功能**：从已解析的试验数据中提取参与机构信息并写入机构明细表。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、线程数等配置
2. **步骤2：数据库初始化**
   - 初始化数据库连接和表结构
3. **步骤3：统计所有记录**
   - 从 `cde_trials` 表中统计 `is_parsed=1` 的记录总数
   - 如果记录数为 0，跳过处理
4. **步骤4：任务分配**
   - 根据记录总数和线程数，将任务划分为多个范围
   - 每个任务负责处理一个记录范围
5. **步骤5：并发执行机构提取任务**
   - 遍历每条记录，解析 `participating_institutions_info` 字段（JSON 格式）
   - 提取机构信息：
     - 机构名称（`institution_name`）
     - 国家或地区（`country_or_region`）
     - 省份（`province`）
     - 城市（`city`）
     - 通讯地址（`postal_address`）
     - 是否牵头单位（`is_lead_unit`）
   - 将机构信息写入 `cde_trials_institutions` 表（按 `registration_number`、`institution_name` upsert）
6. **步骤6：结果汇总和统计**
   - 统计处理总数、成功提取数、提取失败数
   - 计算提取成功率

**并发方式**：支持多线程并发提取（可配置线程数，默认：10）

**配置项**（`config.ini [institution]`）：

- `name`：任务名称（默认：机构提取）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `thread_count`：并发线程数（默认：10）

**数据表**：`cde_trials_institutions`

- `registration_number`：注册号
- `institution_name`：机构名称
- `country_or_region`：国家或地区
- `province`：省份
- `city`：城市
- `postal_address`：通讯地址
- `is_lead_unit`：是否牵头单位（0/1）
- `created_at`：创建时间
- `updated_at`：更新时间

**说明**：

- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成
- 从 `participating_institutions_info` 字段中解析并同步到明细表
- 使用 upsert 机制，避免重复插入

---

### 5. investigator（研究者数据提取）

**功能**：从已解析的试验数据中提取研究者信息并写入研究者明细表。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、线程数等配置
2. **步骤2：数据库初始化**
   - 初始化数据库连接和表结构
3. **步骤3：统计所有记录**
   - 从 `cde_trials` 表中统计 `is_parsed=1` 的记录总数
   - 如果记录数为 0，跳过处理
4. **步骤4：任务分配**
   - 根据记录总数和线程数，将任务划分为多个范围
   - 每个任务负责处理一个记录范围
5. **步骤5：并发执行研究者提取任务**
   - 遍历每条记录，解析 `principal_investigator_info` 字段（JSON 格式）
   - 提取研究者信息：
     - 研究者姓名（`name`）
     - 学历（`degree`）
     - 职称（`professional_title`）
     - 电话（`phone`）
     - 邮箱（`email`）
     - 通讯地址（`postal_address`）
     - 所属机构（`institution_name`）
   - 将研究者信息写入 `cde_trials_investigators` 表（按 `registration_number`、`institution_name`、`name` upsert）
6. **步骤6：结果汇总和统计**
   - 统计处理总数、成功提取数、提取失败数
   - 计算提取成功率

**并发方式**：支持多线程并发提取（可配置线程数，默认：10）

**配置项**（`config.ini [investigator]`）：

- `name`：任务名称（默认：研究者提取）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `thread_count`：并发线程数（默认：10）

**数据表**：`cde_trials_investigators`

- `registration_number`：注册号
- `institution_name`：机构名称
- `name`：研究者姓名
- `degree`：学历
- `professional_title`：职称
- `phone`：电话
- `email`：邮箱
- `postal_address`：通讯地址
- `created_at`：创建时间
- `updated_at`：更新时间

**说明**：

- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成
- 从 `principal_investigator_info` 字段中解析并同步到明细表
- 使用 upsert 机制，避免重复插入

---

### 6. sponsor（申办方数据提取）

**功能**：从已解析的试验数据中提取申办方信息并写入申办方明细表。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、线程数等配置
2. **步骤2：数据库初始化**
   - 初始化数据库连接和表结构
3. **步骤3：统计所有记录**
   - 从 `cde_trials` 表中统计 `is_parsed=1` 的记录总数
   - 如果记录数为 0，跳过处理
4. **步骤4：任务分配**
   - 根据记录总数和线程数，将任务划分为多个范围
   - 每个任务负责处理一个记录范围
5. **步骤5：并发执行申办方提取任务**
   - 遍历每条记录，提取申办方相关信息：
     - 申请人名称（`applicant_name`）
     - 联系人姓名（`contact_name`）
     - 联系人座机（`contact_landline`）
     - 联系人手机（`contact_mobile`）
     - 联系人邮箱（`contact_email`）
     - 联系人地址（`contact_address`）
     - 联系人邮编（`contact_zip_code`）
   - 将申办方信息写入 `cde_trials_sponsors` 表（按 `registration_number`、`institution_name` upsert）
6. **步骤6：结果汇总和统计**
   - 统计处理总数、成功提取数、提取失败数
   - 计算提取成功率

**并发方式**：支持多线程并发提取（可配置线程数，默认：10）

**配置项**（`config.ini [sponsor]`）：

- `name`：任务名称（默认：申办方提取）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `thread_count`：并发线程数（默认：10）

**数据表**：`cde_trials_sponsors`

- `registration_number`：注册号
- `institution_name`：机构名称（通常与申请人名称相同）
- `contact_name`：联系人姓名
- `contact_landline`：联系人座机
- `contact_mobile`：联系人手机
- `contact_email`：联系人邮箱
- `contact_postal_address`：联系人地址
- `contact_postal_code`：联系人邮编
- `created_at`：创建时间
- `updated_at`：更新时间

**说明**：

- 只处理已解析的记录（`is_parsed=1`），确保数据已解析完成
- 从试验主表的申办方相关字段中提取并同步到明细表
- 使用 upsert 机制，避免重复插入

---

### 7. archive（数据归档）

**功能**：归档已处理的文件，并重置解析状态，为下一轮处理做准备。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、下载文件目录、比较目录等配置
2. **步骤2：数据库初始化**
   - 初始化数据库连接和表结构
3. **步骤3：检查更新状态**
   - 检查下载文件目录中最后更新的个数
   - 如果等于 0（表示所有文件已处理），执行归档操作
   - 如果不等于 0，跳过归档
4. **步骤4：创建日期子文件夹**
   - 在比较目录中创建一个以当前日期命名的子文件夹（格式：`YYYYMMDD`）
5. **步骤5：迁移文件**
   - 将下载文件目录中的所有 HTML 文件迁移到日期子目录中
   - 删除下载文件目录中的其他文件（清理目录）
6. **步骤6：重置解析状态**
   - 将 `cde_trials` 表中所有记录的 `is_parsed` 字段设置为 0
   - 为下一轮解析做准备
7. **步骤7：结果汇总和统计**
   - 统计归档文件数、重置记录数等信息

**并发方式**：单线程顺序处理

**配置项**（`config.ini [archive]`）：

- `name`：任务名称（默认：数据归档）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `download_path`：下载文件目录（需要归档的源文件目录）
- `compare_path`：比较目录（归档文件的目标目录，会在其中创建子文件夹）

**说明**：

- 只有当所有文件都已处理完成（最后更新的个数为 0）时才会执行归档
- 归档后会重置所有记录的 `is_parsed=0`，为下一轮数据解析做准备
- 迁移文件后会删除下载文件目录下的所有其他文件，确保目录被清空

---

### 8. compare（数据比较）

**功能**：比较不同版本的数据文件，记录变更信息到变更日志表。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、比较目录、线程数等配置
   - 读取历史记录配置文件，获取已比较的文件列表
2. **步骤2：数据库初始化**
   - 初始化数据库连接和表结构
3. **步骤3：统计需要比较的记录**
   - 获取比较目录中所有子目录的 HTML 文件
   - 筛选出未进行比较的文件（通过历史记录配置文件）
   - 统计需要比较的文件总数
4. **步骤4：任务分配**
   - 根据文件总数和线程数，将任务划分为多个范围
   - 每个任务负责处理一个文件范围
5. **步骤5：并发执行比较任务**
   - 对每个文件进行数据比较：
     - 解析当前版本的 HTML 文件，提取关键字段
     - 查找历史版本文件（按子目录名称降序排列，取第一个文件夹）
     - 比较两个版本的字段差异：
       - 相关注册号（`related_registration_number`）
       - 曾用名（`former_name`）
       - 通俗标题（`popular_title`）
       - 最新方案版本（`latest_protocol_version`）
       - 版本日期（`version_date`）
       - 联系人信息（`contact_name`、`contact_landline`、`contact_mobile`、`contact_email`、`contact_address`、`contact_zip_code`）
       - 资金来源（`funding_source`）
       - 纳入标准（`inclusion_criteria`）
       - 排除标准（`exclusion_criteria`）
       - 受试者保险（`insurance_for_subjects`）
       - 主要研究者信息（`principal_investigator_info`）
       - 参与机构信息（`participating_institutions_info`）
       - 试验状态（`trial_status`）
       - 当前入组数（`current_enrollment_domestic`、`current_enrollment_foreign`）
     - 如果有差异，将变更信息写入 `cde_trials_change_logs` 表
6. **步骤6：更新历史记录**
   - 将已比较的文件记录写入历史记录配置文件
7. **步骤7：结果汇总和统计**
   - 统计处理总数、成功比较数、比较失败数
   - 计算比较成功率

**并发方式**：支持多线程并发比较（可配置线程数，默认：10）

**配置项**（`config.ini [compare]`）：

- `name`：任务名称（默认：数据对比）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `thread_count`：并发线程数（默认：10）
- `compare_dir`：比较目录（包含多个按日期命名的子目录）
- `compared_file`：已比较文件记录文件（用于跳过已比较的文件）

**数据表**：`cde_trials_change_logs`

- `id`：自增主键
- `registration_number`：注册号
- `collect_date`：采集日期
- `related_registration_number_old` / `related_registration_number_new`：相关注册号（旧值/新值）
- `former_name_old` / `former_name_new`：曾用名（旧值/新值）
- `popular_title_old` / `popular_title_new`：通俗标题（旧值/新值）
- `latest_protocol_version_old` / `latest_protocol_version_new`：最新方案版本（旧值/新值）
- `version_date_old` / `version_date_new`：版本日期（旧值/新值）
- `contact_name_old` / `contact_name_new`：联系人姓名（旧值/新值）
- `contact_landline_old` / `contact_landline_new`：联系人座机（旧值/新值）
- `contact_mobile_old` / `contact_mobile_new`：联系人手机（旧值/新值）
- `contact_email_old` / `contact_email_new`：联系人邮箱（旧值/新值）
- `contact_address_old` / `contact_address_new`：联系人地址（旧值/新值）
- `contact_zip_code_old` / `contact_zip_code_new`：联系人邮编（旧值/新值）
- `funding_source_old` / `funding_source_new`：资金来源（旧值/新值）
- `inclusion_criteria_old` / `inclusion_criteria_new`：纳入标准（旧值/新值）
- `exclusion_criteria_old` / `exclusion_criteria_new`：排除标准（旧值/新值）
- `insurance_for_subjects_old` / `insurance_for_subjects_new`：受试者保险（旧值/新值）
- `principal_investigator_info_old` / `principal_investigator_info_new`：主要研究者信息（旧值/新值）
- `participating_institutions_info_old` / `participating_institutions_info_new`：参与机构信息（旧值/新值）
- `trial_status_old` / `trial_status_new`：试验状态（旧值/新值）
- `current_enrollment_domestic_old` / `current_enrollment_domestic_new`：当前入组数（国内，旧值/新值）
- `current_enrollment_foreign_old` / `current_enrollment_foreign_new`：当前入组数（国外，旧值/新值）
- `created_at`：创建时间

**优化特性**：

- 支持跳过已比较的文件（通过历史记录配置文件）
- 只比较两边都存在的文件（按注册号匹配）
- 记录详细的字段变更信息

---

### 9. archive（数据归档）

**功能**：归档已处理的文件，重置解析状态，并将文件打包保存，为下一轮处理做准备。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、下载目录、保存目录、状态文件名等配置
2. **步骤2：重置解析状态**
   - 将 `cde_trials` 表中所有记录的 `is_parsed` 字段设置为 0
   - 为下一轮解析做准备
3. **步骤3：检查更新状态**
   - 读取下载目录状态文件（默认：`status.json`）
   - 检查 `last_updated_count` 是否为 0（表示所有文件已处理）
   - 如果不为 0，跳过归档
4. **步骤4：复制 HTML 文件到 all 目录**
   - 在保存目录中创建 `all` 子目录
   - 将下载目录中的所有 HTML 文件复制到 `all` 目录
   - 文件名规范为注册号（如：`CTR20130017.html`）
5. **步骤5：确定归档日期并确保保存目录存在**
   - 生成当前日期字符串（格式：`YYYYMMDD`）
   - 确保保存目录存在
6. **步骤6：打包文件为 zip**
   - 将下载目录中的所有文件打包为 zip 文件（如：`20260131.zip`）
   - 将 zip 文件保存到保存目录
   - 打包后删除下载目录中的已打包文件，清空目录
7. **步骤7：结果汇总和统计**
   - 统计复制到 all 目录的文件数、归档文件数、重置记录数、失败数等信息

**并发方式**：单线程顺序处理

**配置项**（`config.ini [archive]`）：

- `name`：任务名称（默认：数据归档）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `database_path`：数据库路径
- `download_dir`：下载文件目录（需要归档的源文件目录）
- `save_dir`：保存目录（归档文件的目标目录）
- `status_file`：状态文件名（默认：`status.json`，用于读取 `last_updated_count`）

**说明**：

- 只有当所有文件都已处理完成（`last_updated_count=0`）时才会执行归档
- 归档后会重置所有记录的 `is_parsed=0`，为下一轮数据解析做准备
- 会将 HTML 文件复制到 `all` 目录，同时打包所有文件为 zip 保存
- 打包后会删除下载目录中的已打包文件，确保目录被清空

---

### 10. unregister（注销记录检测）

**功能**：使用 Playwright 浏览器访问试验详情页，检测已注销的试验记录，更新 `cde_trials` 表中的 `delete_status` 字段。

**处理逻辑**：

1. **步骤1：加载配置和初始化**
   - 读取数据库路径、目标 URL、线程数、批量标签数等配置
2. **步骤2：获取待确认的试验记录**
   - 从 `cde_trials` 表中获取 `delete_status=0` 的记录总数
   - 获取这些记录的注册号列表
3. **步骤3：计算任务范围**
   - 根据记录总数和线程数，将任务划分为多个处理范围
4. **步骤4：并发执行注销检测**
   - 使用 async_playwright 并发访问详情页
   - 按 `batch_tab_count` 批量打开浏览器标签页
   - 对每个注册号执行以下操作：
     - 构建详情页 URL（包含注册号作为关键字参数）
     - 打开详情页并等待 DOM 加载完成
     - 根据页面 DOM 判断试验状态：
       - 如果页面显示「获取信息失败！」，标记为已删除（`delete_status=2`）
       - 如果页面表格中显示的注册号与查询一致，标记为存在（`delete_status=1`）
       - 无法判断则跳过更新
5. **步骤5：批量更新数据库**
   - 按批次更新 `cde_trials` 表中的 `delete_status` 字段
6. **步骤6：结果汇总和统计**
   - 统计检测总数、更新记录数、错误数等信息

**并发方式**：支持多线程并发检测（可配置线程数，默认：20）

**配置项**（`config.ini [unregister]`）：

- `name`：任务名称（默认：注销记录检测）
- `enabled`：是否启用
- `log_filename`：日志文件名
- `database_path`：数据库路径
- `target_url`：目标详情页 URL（例如：`http://www.chinadrugtrials.org.cn/clinicaltrials.searchlist.dhtml`）
- `thread_count`：并发线程数（默认：20）
- `batch_tab_count`：每批打开的浏览器标签数（默认：10）
- `page_timeout`：页面加载超时时间（默认：60秒）

**数据表**：`cde_trials`（更新 `delete_status` 字段）

- `delete_status=0`：未确认
- `delete_status=1`：存在
- `delete_status=2`：已删除/不存在

**说明**：

- 使用 Playwright 浏览器自动化访问详情页，真实模拟用户访问
- 批量打开标签页提高检测效率
- 直接更新 `cde_trials` 表中的状态字段，而非写入单独的注销日志表
- 只处理 `delete_status=0` 的记录，避免重复检测

---

## 工作流程建议

### 标准数据采集流程

```
1. scraper      → 抓取所有试验数据（首次运行）
2. erratum      → 修正文件名，确保与注册号一致
3. compare      → 比较数据差异（如果有历史版本）
4. parser       → 解析数据
5. institution  → 提取机构数据
6. investigator → 提取研究者数据
7. sponsor      → 提取申办方数据
8. archive      → 数据归档（当所有文件处理完成后）
9. unregister   → 检测注销记录
```

### 增量更新流程

当需要更新已有数据时，使用 `update` 进行增量更新：

```
1. update       → 滚动更新（从最旧记录开始，分批下载）
2. erratum      → 修正文件名，确保与注册号一致
3. compare      → 比较数据差异
4. parser       → 解析更新的数据
5. institution  → 提取机构数据
6. investigator → 提取研究者数据
7. sponsor      → 提取申办方数据
8. archive      → 数据归档（当所有文件处理完成后）
9. unregister   → 检测注销记录
```

### 数据比较和分析流程

当需要分析数据变更时：

```
1. erratum      → 修正文件名，确保与注册号一致
2. compare      → 数据比较（比较不同版本的数据差异）
3. unregister   → 注销记录检测（检测已注销的试验）
```

### 完整工作流程

完整的端到端流程：

```
1. scraper      → 抓取所有试验数据
2. erratum      → 修正文件名，确保与注册号一致
3. compare      → 比较数据差异（可选）
4. parser       → 解析数据
5. institution  → 提取机构数据
6. investigator → 提取研究者数据
7. sponsor      → 提取申办方数据
8. archive      → 数据归档
9. unregister   → 检测注销记录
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

**`[browser]`**：浏览器配置（用于 scraper 和 update）

- `headless`：是否无头模式运行浏览器
- `slow_mo`：浏览器慢速模式延迟（毫秒）
- `page_timeout`：页面加载超时时间（秒）
- `viewport_width`：视口宽度（像素）
- `viewport_height`：视口高度（像素）
- `locale`：语言环境
- `timezone`：时区
- `permissions`：权限列表（逗号分隔）
- `target_url`：目标网址

### Worker 特定配置

每个 worker 都有独立的配置节，详见各 worker 的配置项说明。

**新增配置节**：

- `[erratum]`：文件名勘误配置
  - `download_path`：下载文件目录
  - 其他通用配置项（`name`、`enabled`、`log_filename`）

---

## 注意事项

### 1. 数据状态标志

- `is_parsed`：是否已解析（0=未解析，1=已解析）

### 2. 执行顺序

- 必须按照标准流程顺序执行，确保数据状态正确
- `erratum` 应在 `parser` 和 `compare` 之前执行，确保文件名与注册号一致
- `parser` 执行后会设置 `is_parsed=1`
- `institution`、`investigator`、`sponsor` 只处理 `is_parsed=1` 的记录（确保数据已解析）
- `archive` 归档后会重置所有记录的 `is_parsed=0`

### 3. 并发控制

- 多线程 workers 需要根据机器性能调整线程数
- 数据库使用 WAL 模式支持并发读写
- `scraper` 和 `update` 使用异步并发，提高抓取效率

### 4. 文件管理

- 下载文件目录和解析文件目录可以相同或不同
- `parser` worker 使用过滤文件清单记录已解析的文件，支持断点续传
- `archive` worker 归档后会删除下载文件目录下的所有其他文件，确保目录被清空
- `compare` worker 需要比较目录包含多个按日期命名的子目录

### 5. 错误处理

- 所有 workers 都有完善的错误处理和日志记录
- 失败记录不会阻塞后续处理
- 建议定期检查日志文件，及时处理错误

### 6. 性能优化

- 使用批量插入和更新减少数据库操作
- 合理配置线程数和最大页数
- 定期清理已处理的历史文件
- 使用过滤文件清单避免重复解析

### 7. 数据一致性

- `update` worker 使用配置文件记录更新位置，确保增量更新的连续性
- `archive` worker 只在所有文件处理完成后执行，确保数据完整性
- `compare` worker 只在下载完成后执行（检查 `last_updated_count == 0`），确保数据完整性

---

## 更新日志

- **2026-02-05**：修正 unregister 和 archive worker 章节，与实际代码一致
  - **unregister worker**：
    - 修正功能描述：使用 Playwright 浏览器访问试验详情页检测注销状态
    - 修正处理逻辑：基于浏览器访问和 DOM 分析，而非文件列表比较
    - 修正配置项：添加 `target_url`、`thread_count`、`batch_tab_count` 等实际使用的配置项
    - 修正数据表：更新 `cde_trials` 表的 `delete_status` 字段，而非使用注销日志表
  - **archive worker**：
    - 修正功能描述：包括复制到 all 目录和打包为 zip 文件
    - 修正处理逻辑：添加文件复制和打包步骤
    - 修正配置项：添加 `save_dir`、`status_file` 等实际使用的配置项

- **2026-02-05**：修正 compare worker 章节，与实际代码一致
  - 修正功能描述：比较下载目录中的 HTML 文件与数据库中的现有记录
  - 修正处理逻辑：包括检查下载完成状态、批量读取文件、批量提交数据库等
  - 修正配置项：移除不存在的 `compare_dir` 和 `compared_file`，添加实际使用的配置项
  - 修正并发方式：默认线程数为 1
  - 修正优化特性：反映实际的优化措施

- **2026-02-05**：更新文档结构，与实际代码一致
  - 添加 `erratum`（文件名勘误）worker 章节
  - 调整 worker 编号顺序，与实际目录结构一致
  - 移除不存在的 `merge` worker 章节
  - 更新工作流程建议，包含 erratum 步骤
  - 修正配置说明和注意事项

- **2026-01-27**：初始版本，完善所有 workers 的功能描述

---

## 相关文档

- [数据库表结构说明-cde_trials](./08、数据库表结构说明-cde_trials.md)
- [项目安装与运行指南](./15、项目安装与运行指南.md)
