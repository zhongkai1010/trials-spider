# CDE 数据库表结构说明

## 📋 数据库概述

**数据库文件**: `data/spider-cde.db`

**用途**: 存储药品审评中心（CDE）的临床试验数据及相关信息

**创建位置**: `apps/cde/database/db.py`

---

## 📁 表结构总览

| 表名                       | 用途               | 主要字段                                                       |
| -------------------------- | ------------------ | -------------------------------------------------------------- |
| `cde_trials`               | 存储临床试验主数据 | registration_number (唯一), drug_name, trial_status, etc.      |
| `cde_trials_change_logs`   | 存储数据变更记录   | registration_number, source_date, compare_date, etc.           |
| `cde_trials_institutions`  | 存储参与机构明细   | registration_number, institution_name, country_or_region, etc. |
| `cde_trials_investigators` | 存储研究者明细     | registration_number, institution_name, name, etc.              |
| `cde_trials_sponsors`      | 存储申办方明细     | registration_number, institution_name, contact_info, etc.      |

---

## 📊 cde_trials 表结构

### 表概述

**表名**: `cde_trials`

**用途**: 存储药品审评中心（CDE）的临床试验主数据

**创建位置**: `apps/cde/database/db.py` - `create_cde_trials_table()`

---

## 📊 表结构

### 基本信息字段

| 序号 | 字段名                        | 数据类型 | 约束            | 默认值        | 说明               |
| ---- | ----------------------------- | -------- | --------------- | ------------- | ------------------ |
| 1    | `id`                          | INTEGER  | PRIMARY KEY     | AUTOINCREMENT | 自增主键           |
| 2    | `registration_number`         | TEXT     | UNIQUE NOT NULL | -             | 注册号（唯一标识） |
| 3    | `first_public_info_date`      | TEXT     |                 | NULL          | 首次公开信息日期   |
| 4    | `related_registration_number` | TEXT     |                 | NULL          | 相关注册号         |
| 5    | `drug_name`                   | TEXT     |                 | NULL          | 药品名称           |
| 6    | `former_name`                 | TEXT     |                 | NULL          | 曾用名             |
| 7    | `drug_type`                   | TEXT     |                 | NULL          | 药品类型           |
| 8    | `acceptance_number`           | TEXT     |                 | NULL          | 受理号             |

### 标题和协议相关字段

| 序号 | 字段名                    | 数据类型 | 约束 | 默认值 | 说明         |
| ---- | ------------------------- | -------- | ---- | ------ | ------------ |
| 9    | `indication`              | TEXT     |      | NULL   | 适应症       |
| 10   | `professional_title`      | TEXT     |      | NULL   | 专业标题     |
| 11   | `popular_title`           | TEXT     |      | NULL   | 通俗标题     |
| 12   | `trial_protocol_number`   | TEXT     |      | NULL   | 试验方案编号 |
| 13   | `latest_protocol_version` | TEXT     |      | NULL   | 最新方案版本 |
| 14   | `version_date`            | TEXT     |      | NULL   | 版本日期     |
| 15   | `combined_medication`     | TEXT     |      | NULL   | 联合用药     |

### 联系人信息字段

| 序号 | 字段名             | 数据类型 | 约束 | 默认值 | 说明       |
| ---- | ------------------ | -------- | ---- | ------ | ---------- |
| 16   | `applicant_name`   | TEXT     |      | NULL   | 申请人名称 |
| 17   | `contact_name`     | TEXT     |      | NULL   | 联系人姓名 |
| 18   | `contact_landline` | TEXT     |      | NULL   | 联系人座机 |
| 19   | `contact_mobile`   | TEXT     |      | NULL   | 联系人手机 |
| 20   | `contact_email`    | TEXT     |      | NULL   | 联系人邮箱 |
| 21   | `contact_address`  | TEXT     |      | NULL   | 联系人地址 |
| 22   | `contact_zip_code` | TEXT     |      | NULL   | 联系人邮编 |

### 试验设计相关字段

| 序号 | 字段名                 | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | ---------------------- | -------- | ---- | ------ | -------- |
| 23   | `trial_purpose`        | TEXT     |      | NULL   | 试验目的 |
| 24   | `trial_classification` | TEXT     |      | NULL   | 试验分类 |
| 25   | `trial_phase`          | TEXT     |      | NULL   | 试验阶段 |
| 26   | `design_type`          | TEXT     |      | NULL   | 设计类型 |
| 27   | `randomization`        | TEXT     |      | NULL   | 随机化   |
| 28   | `blinding`             | TEXT     |      | NULL   | 盲法     |
| 29   | `trial_scope`          | TEXT     |      | NULL   | 试验范围 |

### 受试者相关字段

| 序号 | 字段名               | 数据类型 | 约束 | 默认值 | 说明       |
| ---- | -------------------- | -------- | ---- | ------ | ---------- |
| 30   | `age`                | TEXT     |      | NULL   | 年龄       |
| 31   | `gender`             | TEXT     |      | NULL   | 性别       |
| 32   | `healthy_volunteers` | TEXT     |      | NULL   | 健康志愿者 |
| 33   | `inclusion_criteria` | TEXT     |      | NULL   | 纳入标准   |
| 34   | `exclusion_criteria` | TEXT     |      | NULL   | 排除标准   |

### 试验药物相关字段

| 序号 | 字段名         | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | -------------- | -------- | ---- | ------ | -------- |
| 35   | `test_drug`    | TEXT     |      | NULL   | 试验药物 |
| 36   | `control_drug` | TEXT     |      | NULL   | 对照药物 |

### 终点指标字段

| 序号 | 字段名                | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | --------------------- | -------- | ---- | ------ | -------- |
| 37   | `primary_endpoints`   | TEXT     |      | NULL   | 主要终点 |
| 38   | `secondary_endpoints` | TEXT     |      | NULL   | 次要终点 |

### 管理相关字段

| 序号 | 字段名                            | 数据类型 | 约束 | 默认值 | 说明           |
| ---- | --------------------------------- | -------- | ---- | ------ | -------------- |
| 39   | `data_monitoring_committee`       | TEXT     |      | NULL   | 数据监查委员会 |
| 40   | `insurance_for_subjects`          | TEXT     |      | NULL   | 受试者保险     |
| 41   | `principal_investigator_info`     | TEXT     |      | NULL   | 主要研究者信息 |
| 42   | `participating_institutions_info` | TEXT     |      | NULL   | 参与机构信息   |
| 43   | `ethics_committee_info`           | TEXT     |      | NULL   | 伦理委员会信息 |

### 试验状态字段

| 序号 | 字段名              | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | ------------------- | -------- | ---- | ------ | -------- |
| 44   | `trial_status`      | TEXT     |      | NULL   | 试验状态 |
| 45   | `trial_status_desc` | TEXT     |      | NULL   | 状态描述 |

### 入组人数文本字段

| 序号 | 字段名                    | 数据类型 | 约束 | 默认值 | 说明               |
| ---- | ------------------------- | -------- | ---- | ------ | ------------------ |
| 46   | `target_enrollment`       | TEXT     |      | NULL   | 目标入组人数文本   |
| 47   | `current_enrollment`      | TEXT     |      | NULL   | 已入组人数文本     |
| 48   | `total_actual_enrollment` | TEXT     |      | NULL   | 实际入组总人数文本 |

### 入组人数字段（国内）

| 序号 | 字段名                             | 数据类型 | 约束 | 默认值 | 说明                   |
| ---- | ---------------------------------- | -------- | ---- | ------ | ---------------------- |
| 49   | `target_enrollment_domestic`       | INTEGER  |      | NULL   | 目标入组人数（国内）   |
| 50   | `current_enrollment_domestic`      | INTEGER  |      | NULL   | 当前入组人数（国内）   |
| 51   | `total_actual_enrollment_domestic` | INTEGER  |      | NULL   | 总实际入组人数（国内） |

### 入组人数字段（国外）

| 序号 | 字段名                            | 数据类型 | 约束 | 默认值 | 说明                   |
| ---- | --------------------------------- | -------- | ---- | ------ | ---------------------- |
| 52   | `target_enrollment_foreign`       | INTEGER  |      | NULL   | 目标入组人数（国外）   |
| 53   | `current_enrollment_foreign`      | INTEGER  |      | NULL   | 当前入组人数（国外）   |
| 54   | `total_actual_enrollment_foreign` | INTEGER  |      | NULL   | 总实际入组人数（国外） |

### 时间相关字段（国内）

| 序号 | 字段名                           | 数据类型 | 约束 | 默认值 | 说明                     |
| ---- | -------------------------------- | -------- | ---- | ------ | ------------------------ |
| 55   | `first_consent_date_domestic`    | TEXT     |      | NULL   | 首次知情同意日期（国内） |
| 56   | `first_enrollment_date_domestic` | TEXT     |      | NULL   | 首次入组日期（国内）     |
| 57   | `completion_date_domestic`       | TEXT     |      | NULL   | 完成日期（国内）         |

### 时间相关字段（国外）

| 序号 | 字段名                          | 数据类型 | 约束 | 默认值 | 说明                     |
| ---- | ------------------------------- | -------- | ---- | ------ | ------------------------ |
| 58   | `first_consent_date_foreign`    | TEXT     |      | NULL   | 首次知情同意日期（国外） |
| 59   | `first_enrollment_date_foreign` | TEXT     |      | NULL   | 首次入组日期（国外）     |
| 60   | `completion_date_foreign`       | TEXT     |      | NULL   | 完成日期（国外）         |

### 结果相关字段

| 序号 | 字段名                           | 数据类型 | 约束 | 默认值 | 说明             |
| ---- | -------------------------------- | -------- | ---- | ------ | ---------------- |
| 61   | `clinical_trial_results_summary` | TEXT     |      | NULL   | 临床试验结果摘要 |

### 状态和控制字段

| 序号 | 字段名          | 数据类型 | 约束 | 默认值 | 说明       |
| ---- | --------------- | -------- | ---- | ------ | ---------- |
| 62   | `is_parsed`     | INTEGER  |      | 0      | 是否已解析 |
| 63   | `delete_status` | INTEGER  |      | 0      | 删除状态   |

### 时间戳字段

| 序号 | 字段名       | 数据类型  | 约束 | 默认值            | 说明         |
| ---- | ------------ | --------- | ---- | ----------------- | ------------ |
| 64   | `created_at` | TIMESTAMP |      | CURRENT_TIMESTAMP | 记录创建时间 |
| 65   | `updated_at` | TIMESTAMP |      | CURRENT_TIMESTAMP | 记录更新时间 |

---

## 🔑 主键

- **主键字段**: `id`
- **类型**: INTEGER
- **说明**: 自增主键，用于唯一标识每条记录

## 🆔 唯一标识

- **唯一字段**: `registration_number`
- **类型**: TEXT
- **说明**: 临床试验的唯一注册号，用于业务唯一标识

---

## 📝 字段详细说明

> **说明**: 以下字段说明基于《药物临床试验登记填写指南（V2.0版）》。字段标注说明：
>
> - **首次必填项** (\*): 首次提交时必须填写，否则无法提交
> - **首次选填项**: 首次提交时若暂无此项信息，可以不填
> - **不可更新项**: 条目内容一经公示后申请人不可自行更新
> - **可更新项**: 条目内容在公示后申请人可以根据试验情况进行更新
> - **公示项**: 条目信息对公众公示
> - **不公示项**: 条目信息不对公众公示，仅用于监管目的

### 1. registration_number (注册号)

- **类型**: TEXT
- **约束**: PRIMARY KEY
- **性质**: 不可更新项、公示项
- **说明**: 临床试验的唯一注册号，作为主键使用
- **格式**: 格式为"CTR**\*\*\*\***"，其中"CTR"是"Clinical Trials Register"的简称，3个字母后为8位阿拉伯数字，前4位为该临床试验登记的年份，后4位为该试验在本年份登记的流水号
- **示例**: "CTR20200001" 指2020年在登记平台登记并完成首次提交的第1个药物临床试验
- **注意**: 试验信息首次提交后由平台系统按照编号原则自动赋予登记号

### 2. first_public_info_date (首次公开信息日期)

- **类型**: TEXT
- **说明**: 信息首次公开的日期

### 3. related_registration_number (相关登记号)

- **类型**: TEXT
- **性质**: 可更新项、公示项
- **说明**: 如果试验药的其他临床试验已经在平台进行过登记，即已经具有平台赋予的其他试验登记号，则需在平台自动赋予的登记号下方的"相关登记号"下拉框内选择该试验药其他所有临床试验的登记号，包括已完成的试验和未完成的试验

### 4. drug_name (药物名称)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、选择公示项
- **说明**: 指申请开展临床试验时申报药物的名称。该信息由登记平台自动关联，不需登记人填写。登记人需选择该条目是否愿意被公示

### 5. former_name (曾用名)

- **类型**: TEXT
- **性质**: 首次选填项、可更新项、选择公示项
- **说明**: 如果试验药曾使用过不同于平台自动关联入登记表的名称，如在该试验药的其他临床试验中，或在临床申请技术审评的申报资料中所使用的名称，或通用名等，需在"曾用名"文本框内登记其他名称。每个文本框填写一个曾用名，如果有多个曾用名，点击文本框右侧的"+"增加文本框逐一填写。如果登记人选择药物名称"不公示"，则"曾用名"也不公示

### 6. drug_type (药物类型)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 按照申请临床时所定义的药物类型，在中药/天然药物、化学药物或生物制品中勾选其一

### 7. acceptance_number (受理号/备案号)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、选择公示项
- **说明**: 申请开展临床试验时的申报受理号。登记平台支持相同药物不同规格的受理号同时进行登记，如选择同时登记，此处将同时列出不同规格的受理号，该信息由登记平台系统自动关联，不需登记人填写；对于按照备案制管理的化学药生物等效性试验，如已完成备案，此处将自动关联为备案号，也不需登记人填写，但登记人需选择该条目是否愿意被公示

### 8. indication (适应症)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 该临床试验所针对的主要疾病状态，其中的医学术语关键词应参考和采用普遍应用的美国国立医学图书馆（NLM）编订的MeSH主题词填写，适应症的描述应清晰简洁，避免缩写和简略语

### 9. professional_title (试验专业题目)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 试验专业题目应通过准确的医学术语进行专业的描述，尽量与方案保持一致。请勿超过500个汉字
- **示例**:
  - "评价人肠道病毒71型（EV71）灭活疫苗安全性和有效性的随机、双盲、安慰剂对照的III期临床试验"
  - "格列美脲与二甲双胍联用对2型糖尿病患者餐后的β细胞功能、新陈代谢和氧化应激的影响研究"

### 10. popular_title (试验通俗题目)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 试验通俗题目应采用非专业词汇描述，非专业的一般公众可理解其含义。请勿超过300个汉字
- **示例**:
  - "评价手足口病疫苗的安全性和有效性研究"
  - "格列美脲与二甲双胍合用时对糖尿病患者饭后新陈代谢的影响研究"

### 11. trial_protocol_number (试验方案编号)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 试验方案编号是临床试验申请人对某个试验方案自行编码的代号，须与临床申请技术审评时的申报资料一致。需注意一个试验方案对应一个专属编号。除特殊情况外，试验方案编号不可变更
- **示例**: "GSK025"；"CP12-0922"

### 12. latest_protocol_version (方案最新版本号)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 填写方案的最新版本号，其应与最新的伦理批准信息保持一致。此处填写的版本号信息将自动同步至模块七（临床试验方案）

### 13. version_date (版本日期)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 首先选择方案是否有版本日期，如选择"有"，填写最新版方案对应的版本日期。如选择"无"，版本日期栏将自动替换为NA。此处填写的版本日期信息将自动同步至模块七（临床试验方案）

### 14. combined_medication (是否联合用药)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 根据登记的临床试验方案，确定该方案是否为获准开展的联合用药方案

### 15-21. 申请人信息字段

#### 15. applicant_name (申请人名称)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 不可更新项、公示项
- **说明**: 指开展临床试验的责任主体。该信息与临床试验的申请表信息进行自动关联，登记人不能修改。信息公示时仅显示临床试验申请表中的申请人信息。存储为JSON字符串数组，可能包含多个申请人（如多个公司联合申请）

#### 16. contact_name (联系人姓名)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 应登记代表试验申请人负责该临床试验的国内联系人姓名（由申请人任命或委托），联系人应为对该临床试验有全面认知和理解、能回答药监部门以及非专业人员（如社会公众和欲了解和参加试验的患者）询问的专业人士

#### 17. contact_landline (联系人座机)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 填写该联系人的国内电话号码（填写阿拉伯数字），可为固定直拨座机或包含分机号，格式为"区号-电话号-分机号"，如无分机号可不填。所登记号码应确保可以接通该联系人。一个文本框只能填写一个电话号码，如有多个联系人座机，选择"+"逐行填写

#### 18. contact_mobile (联系人手机号)

- **类型**: TEXT
- **性质**: 首次选填项、可更新项、公示项
- **说明**: 填写该联系人的国内手机号码，所登记号码应确保可以接通该联系人。一个文本框只能填写一个手机号码，如有多个联系人手机号，选择"+"逐行填写

#### 19. contact_email (联系人Email)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 填写该联系人常用的Email地址，应确保正常可用

#### 20. contact_address (联系人邮政地址)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 根据下拉菜单信息，对应选择该联系人国内邮政地址省份、城市信息，并填写详细邮政地址信息，应确保通过该方式可收到投递信件

#### 21. contact_zip_code (联系人邮编)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 填写与上述邮政地址相对应的邮编（阿拉伯数字）

### 22-28. 试验设计字段

#### 22. trial_purpose (试验目的)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 即开展该临床试验的理由和意图，可较详细和全面的进行阐述，但请勿超过500个汉字
- **示例**:
  - "试验目的是研究格列美脲对同时使用二甲双胍稳定控制血糖的2型糖尿病患者的餐后新陈代谢和氧化应激相关的若干参数的影响"
  - "验证接受常规药物加用MT993药物治疗的糖尿病患者发生严重不良反应的比例不高于接受常规药物加安慰剂治疗的患者。主要目的是确定接受常规治疗的2型糖尿病患者加用MT993治疗的安全性特征，同时评估任何潜在的心血管风险"

#### 23. trial_classification (试验分类)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在安全性、有效性、安全性和有效性、生物等效性试验/生物利用度试验或药代动力学/药效动力学试验中勾选一项，如均不相符，可勾选最后一项"其他"，则需在其后文本框内简要说明
- **选项说明**:
  - **安全性**: 临床试验仅评估研究药物在试验计划的使用情况下的安全性
  - **有效性**: 临床试验仅考量研究药物作用于疾病或健康状态的效果
  - **安全性和有效性**: 临床试验同时考量和评价研究药物的安全性和有效性
  - **生物等效性试验/生物利用度试验**: 生物利用度指药物活性成分从制剂释放吸收进入全身循环的程度和速度；生物等效性试验指用生物利用度研究的方法，以药代动力学参数为指标，比较同一种药物的相同或者不同剂型的制剂，在相同的试验条件下，其活性成份吸收程度和速度有无统计学差异的人体试验
  - **药代动力学/药效动力学试验**: 药物在机体一段时间内的行为，包括吸收、组织分布和定位、生物转化和排泄的过程称为药代动力学；药物对生物系统的作用称为药效动力学

#### 24. trial_phase (试验分期)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在Ⅰ期、Ⅱ期、Ⅲ期或IV期中勾选其一，若均不相符，可勾选最后一项"其他"，并简要说明理由。如为III期，需提供获准开展III期的证明性文件
- **选项说明**:
  - **I期临床试验**: 初步的临床药理学及人体安全性评价试验。观察人体对于新药的耐受程度和药代动力学，为制定给药方案提供依据
  - **II期临床试验**: 治疗作用初步评价阶段。其目的是初步评价药物对目标适应症患者的治疗作用和安全性，也包括为III期临床试验研究设计和给药剂量方案的确定提供依据
  - **III期临床试验**: 治疗作用确证阶段。其目的是进一步验证药物对目标适应症患者的治疗作用和安全性，评价利益与风险关系，最终为药物注册申请的审查提供充分的依据。试验一般应为具有足够样本量的随机盲法对照试验
  - **IV期临床试验**: 新药上市后应用研究阶段。其目的是考察在广泛使用条件下的药物的疗效和不良反应，评价在普通或者特殊人群中使用的利益与风险关系以及改进给药剂量等

#### 25. design_type (设计类型)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在平行分组、交叉设计、析因设计或单臂试验中勾选其一
- **选项说明**:
  - **平行分组设计**: 是最常用的临床试验设计类型，可为试验药设置一个或多个对照组，试验药也可设多个剂量组。对照组可分为阳性或阴性对照
  - **交叉设计**: 是按事先设计好的试验次序，在各个时期对受试者逐一实施各种处理，以比较各处理组间的差异
  - **析因设计**: 是通过试验用药物剂量的不同组合，对两个或多个试验用药物同时进行评价，不仅可检验每个试验用药物各剂量间的差异，而且可以检验各试验用药物间是否存在交互作用
  - **单臂试验**: 即没有对照比较组的单组试验

#### 26. randomization (随机化)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在随机化或非随机化中勾选其一。随机化是使临床试验中的受试者有同等的机会被分配到试验组或对照组中，而不受研究者和/或受试者主观意愿的影响，可以使各处理组的各种影响因素（包括已知和未知的因素）分布趋于相似

#### 27. blinding (盲法)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在双盲、单盲或开放中勾选其一。盲法是为了控制临床试验过程中和解释结果时产生偏倚的措施之一
- **选项说明**:
  - **双盲**: 试验中研究者和试验受试者均不知道研究药物对受试者的具体配发情况
  - **单盲**: 仅研究者或受试者一方不知道研究药物在受试者中的具体配发情况
  - **开放**: 某些情况下，由于特殊原因无法进行盲法试验时，则为非盲的开放试验

#### 28. trial_scope (试验范围)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在"国内试验"、"国际多中心试验"或"其他"中勾选其一。国内试验指试验的所有参加机构均在我国境内；国际多中心试验指其中有的试验机构（至少一个）在我国境外。如均不适用，可勾选"其他"，并简要说明原因

### 29-33. 受试者相关字段

#### 29. age (年龄)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 在两个文本框内分别对应填写受试者的最小年龄和最大年龄，均填写阿拉伯数字，并在其后选择单位：岁、月、周、天、无限制。如果没有最小或最大年龄限制则应选择"无下限"或"无上限"，系统将在相应年龄文本框中自动替换为"无"

#### 30. gender (性别)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 选择受试者的生理性别。如果仅有男性或女性参加试验，则仅勾选男性或女性选项前的单选框；若受试者包含有男性和女性，则勾选"男性+女性"项

#### 31. healthy_volunteers (健康受试者)

- **类型**: TEXT
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 是否选择无患疾病及相关疾病和症状的人参加试验，应与受试者的入选/排除标准相符

#### 32. inclusion_criteria (入选标准)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 入选标准是受试者入选应符合的条件。每行填写一条标准，对应一个序号。登记人可自行选择"+"增加或选择"-"删除文本框。单条请勿超过1000个汉字

#### 33. exclusion_criteria (排除标准)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 排除标准是受试者的排除条件，只要符合其中之一则不能参加临床试验。每行填写一条标准，对应一个序号。登记人可自行选择"+"增加或选择"-"删除文本框。单条请勿超过1000个汉字

### 34-35. 试验药物字段（JSON 格式）

#### 34. test_drug (试验药)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次必填项、不可更新项（仅可以新增）、公示项
- **说明**: 存储试验药物的详细信息列表。信息首次公示后，若试验过程中试验药批号及相关信息有增加，可通过点击表格后的"+"，增加单元格，填写新增加信息。该项为可更新项，但只能在已公示信息的基础上增加行信息，而不能自行修改已公示信息
- **包含信息**:
  - **名称**: 中文通用名、英文通用名、商品名称（如没有商品名称，填写NA）
  - **生产信息/批号**: 生产厂名称、生产厂详细地址、生产日期/有效期至/批号（不公示项）
  - **用法**: 剂型、规格、用法用量、用药时程（每行请勿超过150个汉字）

#### 35. control_drug (对照药)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次选填项、不可更新项（仅可以新增）、公示项
- **说明**: 存储对照药物的详细信息列表。阳性对照药须登记通用名、英文名及商品名。安慰剂如为注射途径必须写明其全部成分。填写要求同试验药

### 36-37. 终点指标字段（JSON 格式）

#### 36. primary_endpoints (主要终点指标及评价时间)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次必填项、不可更新项（仅可以新增）、公示项
- **说明**: 主要终点指标是指试验中与研究目的密切关联的用于检测研究药物效应的关键指标。"评价时间"项下对应处填写评估判定该终点指标的时间点。根据终点指标性质选择与研究药物的有效性或安全性的关联性，对应勾选"有效性指标"、"安全性指标"或"有效性指标+安全性指标"。须准确填写指标的全称，语言应清晰简洁，请勿超过100个汉字。信息首次公示后，若试验过程中主要终点指标及评价时间有增加，则只能在已公示信息的基础上增加信息，而不能自行修改已公示的终点指标信息

#### 37. secondary_endpoints (次要终点指标及评价时间)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次选填项、不可更新项（仅可以新增）、公示项
- **说明**: 次要终点指标是指用于检测药物效应的次要指标。指标名称和评价时间的填写要求同"主要终点指标及评价时间"

### 38-42. 管理相关字段

#### 38. data_monitoring_committee (数据安全监查委员会，DMC)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 明确该试验有无委托数据安全监查委员会（Data Monitoring Committee，DMC）。DMC应由独立（于研究者外）的科学家组成，并受申请人委托负责监查某试验研究的安全性和科学诚信，同时评估研究药物的有效性、危害性或无效而给予申请人是否终止试验的建议。首次登记时该条目须按照实际情况登记，之后若有变化则须及时进行信息更新。若登记为"有"，则必须在其后"成员名单"文本框内填写成员姓名，每个文本框中仅限输入一个成员姓名，如有多个成员，点击"+"新增文本框逐一填写。DMC名单仅用于监管目的，不公示

#### 39. insurance_for_subjects (为受试者购买试验伤害保险)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 明确该试验有无为受试者购买试验伤害保险。首次登记时该条目须按照实际情况登记，之后若有变化则须及时进行信息更新。若登记为"有"，则必须上传伤害赔偿保险等协议文件（PDF），附件需小于20M。该文件仅用于监管目的，不公示

#### 40. principal_investigator_info (主要研究者信息)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次必填项（姓名）、可更新项、公示项
- **说明**: 主要研究者指试验总负责人，多中心试验时负责各中心间的协调工作。主要研究者不止一人时，需点击"+"，新增文本框逐一填写。如无主要研究者，在姓名处填写"无"即可，其余信息可不填。包含字段：姓名、学位、职称、电话、Email、邮政地址、邮编、单位名称

#### 41. participating_institutions_info (各参加机构信息)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次选填项、可更新项、公示项
- **说明**: 填写参与试验的所有临床试验机构名称全名及地点，以及各机构的（主要）研究者姓名。每行对应一个试验机构及序号，第一行应登记组长机构及主要研究者信息，以下登记其他临床机构及该机构的负责研究者信息。对于国际多中心试验，应填写参与试验的全部国内和国外机构。包含字段：机构名称、（主要）研究者、国家或地区、省（州）、城市

#### 42. ethics_committee_info (伦理委员会信息)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次必填项、不可更新项（仅可以新增）、公示项
- **说明**: 临床试验必须经过伦理委员会审核批准后方可招募第一例受试者。伦理委员会的责任是审核试验方案和知情同意书等，并监察试验方案的执行过程以保护受试者的权益。仅伦理委员会名称、审查结论和审查日期三项信息予以公示，其余信息均不公示，仅用于监管目的。信息首次公示后，若试验过程中该项信息发生改变，可通过点击"+"增加行填写新增加信息，但只能在已公示信息的基础上增加行信息，而不能自行修改已公示信息。包含字段：名称、审查结论（同意/修改后同意/不同意）、伦理批件/备案证明文件、批准日期/备案日期、知情同意书、成员姓名、IRB/EC联系人信息

### 43. trial_status (试验状态)

- **类型**: TEXT
- **性质**: 首次必填项、可更新项、公示项
- **说明**: 国际多中心试验时，以下状态均指国内总体试验状态
- **状态选项**:
  - **进行中**: 包含尚未招募、招募中、招募完成3种状态
  - **已完成**: 该临床试验正常完成，按照临床方案已经完成计划的试验数据的全部临床收集工作
  - **主动暂停**: 指申请人由于某种原因主动暂停了（可能再启动并继续进行）该临床试验的进程
  - **主动终止**: 指申请人由于某种原因主动停止了（不再启动）该临床试验的进程
  - **IEC/IRB暂停**: 指由于某种原因，临床试验被伦理委员会叫停（可能再启动并继续进行）
  - **责令暂停**: 由于某种原因，临床试验被药品监管部门叫停（可能再启动并继续进行）
  - **IEC/IRB终止**: 指该临床试验进程被IEC/IRB终止（不再启动）
  - **责令终止**: 由于某种原因，临床试验被药品监管部门终止（不再启动）

### 44. trial_status_desc (状态描述)

- **类型**: TEXT
- **说明**: 试验状态的文字描述，保留页面原始展示的状态说明

### 45-47. 入组人数文本字段

#### 45. target_enrollment (目标入组人数文本)

- **类型**: TEXT
- **说明**: 目标入组人数的原始文本，如页面上为「100 例」等非数字形式时保留原文

#### 46. current_enrollment (已入组人数文本)

- **类型**: TEXT
- **说明**: 已入组人数的原始文本，如页面上为「50 例」等非数字形式时保留原文

#### 47. total_actual_enrollment (实际入组总人数文本)

- **类型**: TEXT
- **说明**: 实际入组总人数的原始文本，如页面上为非数字形式时保留原文

### 48-53. 入组人数字段

#### 48. target_enrollment_domestic (目标入组人数（国内）)

- **类型**: INTEGER
- **性质**: 首次必填项、不可更新项、公示项
- **说明**: 填写试验方案中估算的样本量。如为国际多中心临床试验，此栏仅填写国内估算的样本量

#### 49. current_enrollment_domestic (已入组人数（国内）)

- **类型**: INTEGER
- **性质**: 可更新项、公示项
- **说明**: 试验过程中根据试验进展或阶段如实填写已入组例数，即已分配治疗组或给药的例数。如实际入组总人数（国内）已确定，该信息应与其保持一致。如为国际多中心临床试验，此栏仅填写国内已入组的样本量

#### 50. total_actual_enrollment_domestic (实际入组总人数（国内）)

- **类型**: INTEGER
- **性质**: 不可更新项、公示项
- **说明**: 试验状态为已完成时填写实际入组的总体样本量。如为国际多中心临床试验，此栏仅填写国内已入组的总体样本量

#### 51. target_enrollment_foreign (目标入组人数（国际）)

- **类型**: INTEGER
- **性质**: 不可更新项、公示项
- **说明**: 如为国际多中心临床试验，此栏填写试验的总体估算样本量（含国内样本量）

#### 52. current_enrollment_foreign (已入组人数（国际）)

- **类型**: INTEGER
- **性质**: 可更新项、公示项
- **说明**: 如为国际多中心临床试验，此栏填写已分配治疗组或给药的例数（含国内样本量）。如实际入组总人数（国际）已确定，该信息应与其保持一致

#### 53. total_actual_enrollment_foreign (实际入组总人数（国际）)

- **类型**: INTEGER
- **性质**: 不可更新项、公示项
- **说明**: 如为国际多中心临床试验，此栏填写试验实际入组总体样本量（含国内样本量）

### 54-59. 时间相关字段

#### 54. first_consent_date_domestic (第一例受试者签署知情同意书日期（国内）)

- **类型**: TEXT
- **性质**: 不可更新项、公示项
- **说明**: 根据试验的实际进展状态如实填写第一例受试者签署知情同意书日期（国内）。第一例受试者签署知情同意书日期（国内）应晚于首次伦理委员会的批准日期

#### 55. first_enrollment_date_domestic (第一例受试者入组日期（国内）)

- **类型**: TEXT
- **性质**: 不可更新项、公示项
- **说明**: 根据试验的实际进展状态如实填写第一例受试者入组日期（国内）

#### 56. completion_date_domestic (试验完成日期（国内）)

- **类型**: TEXT
- **性质**: 不可更新项、公示项
- **说明**: 根据试验的实际进展状态如实填写试验完成日期（国内）。如试验状态选择暂停或终止类别，试验完成日期则相应替换为试验暂停日期（国内）或试验终止日期（国内）

#### 57-59. 时间相关字段（国外）

- **first_consent_date_foreign** (第一例受试者签署知情同意书日期（国外）)
- **first_enrollment_date_foreign** (第一例受试者入组日期（国外）)
- **completion_date_foreign** (试验完成日期（国外）)
- **性质**: 不可更新项、公示项
- **说明**: 如为国际多中心试验，需填写国际部分的时间信息。国际部分信息之间也应符合相应的逻辑关系或时间关系，例如第一例受试者入组日期（国际）应晚于第一例受试者签署知情同意书日期（国际）等

### 60. clinical_trial_results_summary (临床试验结果摘要)

- **类型**: TEXT (JSON 数组字符串)
- **性质**: 首次选填项、不可更新项（仅可以新增）、公示项
- **说明**: 通常情况下，一项临床试验仅需上传一次临床试验结果，登记人根据实际情况在此填写终版文件（含签字或盖章）的版本号和版本日期（如选择"无"，版本日期自动替换为NA），并上传附件，每次仅可上传一个PDF文件，多个PDF需要合并后上传，附件需小于20M。一经审核完毕，登记人将不可自行删除已上传结果附件。如需再次上传临床试验结果文件，点击"+"增加行，填写新增加信息。申请人上传试验结果超过2次时（含2次），需在"备注说明"栏填写理由后方可提交。附件结果摘要和备注说明仅用于监管目的，为非公示项

### 61-65. 字段说明

- **clinical_trial_results_summary** (临床试验结果摘要): 存储临床试验结果的摘要信息
- **is_parsed** (是否已解析): 标记数据是否已被解析，0=未解析，1=已解析
- **delete_status** (删除状态): 标记数据删除状态，0=未确认，1=存在，2=已删除
- **created_at** (创建时间): 记录首次插入的时间戳
- **updated_at** (更新时间): 记录最后更新的时间戳

---

## 📊 cde_trials_change_logs 表结构

### 表概述

**表名**: `cde_trials_change_logs`

**用途**: 存储临床试验数据的变更记录

**创建位置**: `apps/cde/database/db.py` - `create_cde_trials_change_logs_table()`

### 表结构

| 序号 | 字段名                            | 数据类型 | 约束        | 默认值            | 说明               |
| ---- | --------------------------------- | -------- | ----------- | ----------------- | ------------------ |
| 1    | `id`                              | INTEGER  | PRIMARY KEY | AUTOINCREMENT     | 自增主键           |
| 2    | `registration_number`             | TEXT     | NOT NULL    | -                 | 注册号             |
| 3    | `source_date`                     | TEXT     | NOT NULL    | -                 | 来源时间           |
| 4    | `compare_date`                    | TEXT     | NOT NULL    | -                 | 比较时间           |
| 5    | `related_registration_number_old` | TEXT     |             | NULL              | 相关注册号（旧值） |
| 6    | `related_registration_number_new` | TEXT     |             | NULL              | 相关注册号（新值） |
| ...  | ...                               | ...      | ...         | ...               | ...                |
| 38   | `created_at`                      | TEXT     |             | CURRENT_TIMESTAMP | 创建时间           |

---

## 📊 cde_trials_institutions 表结构

### 表概述

**表名**: `cde_trials_institutions`

**用途**: 存储临床试验参与机构的明细数据

**创建位置**: `apps/cde/database/db.py` - `create_cde_trials_institutions_table()`

### 表结构

| 序号 | 字段名                | 数据类型  | 约束        | 默认值            | 说明           |
| ---- | --------------------- | --------- | ----------- | ----------------- | -------------- |
| 1    | `id`                  | INTEGER   | PRIMARY KEY | AUTOINCREMENT     | 自增主键       |
| 2    | `registration_number` | TEXT      | NOT NULL    | -                 | 注册号         |
| 3    | `institution_name`    | TEXT      |             | NULL              | 机构名称       |
| 4    | `country_or_region`   | TEXT      |             | NULL              | 国家/地区      |
| 5    | `province`            | TEXT      |             | NULL              | 省份           |
| 6    | `city`                | TEXT      |             | NULL              | 城市           |
| 7    | `postal_address`      | TEXT      |             | NULL              | 通讯地址       |
| 8    | `is_lead_unit`        | INTEGER   |             | 0                 | 是否为牵头单位 |
| 9    | `created_at`          | TIMESTAMP |             | CURRENT_TIMESTAMP | 创建时间       |
| 10   | `updated_at`          | TIMESTAMP |             | CURRENT_TIMESTAMP | 更新时间       |

---

## 📊 cde_trials_investigators 表结构

### 表概述

**表名**: `cde_trials_investigators`

**用途**: 存储临床试验研究者的明细数据

**创建位置**: `apps/cde/database/db.py` - `create_cde_trials_investigators_table()`

### 表结构

| 序号 | 字段名                      | 数据类型  | 约束        | 默认值            | 说明             |
| ---- | --------------------------- | --------- | ----------- | ----------------- | ---------------- |
| 1    | `id`                        | INTEGER   | PRIMARY KEY | AUTOINCREMENT     | 自增主键         |
| 2    | `registration_number`       | TEXT      | NOT NULL    | -                 | 注册号           |
| 3    | `institution_name`          | TEXT      | NOT NULL    | -                 | 机构名称         |
| 4    | `name`                      | TEXT      |             | NULL              | 研究者姓名       |
| 5    | `degree`                    | TEXT      |             | NULL              | 学历             |
| 6    | `professional_title`        | TEXT      |             | NULL              | 专业职称         |
| 7    | `phone`                     | TEXT      |             | NULL              | 电话             |
| 8    | `email`                     | TEXT      |             | NULL              | 邮箱             |
| 9    | `postal_address`            | TEXT      |             | NULL              | 通讯地址         |
| 10   | `postal_code`               | TEXT      |             | NULL              | 邮政编码         |
| 11   | `country_or_region`         | TEXT      |             | NULL              | 国家/地区        |
| 12   | `province`                  | TEXT      |             | NULL              | 省份             |
| 13   | `city`                      | TEXT      |             | NULL              | 城市             |
| 14   | `is_principal_investigator` | INTEGER   | NOT NULL    | 0                 | 是否为主要研究者 |
| 15   | `created_at`                | TIMESTAMP |             | CURRENT_TIMESTAMP | 创建时间         |
| 16   | `updated_at`                | TIMESTAMP |             | CURRENT_TIMESTAMP | 更新时间         |

---

## 📊 cde_trials_sponsors 表结构

### 表概述

**表名**: `cde_trials_sponsors`

**用途**: 存储临床试验申办方的明细数据

**创建位置**: `apps/cde/database/db.py` - `create_cde_trials_sponsors_table()`

### 表结构

| 序号 | 字段名                   | 数据类型  | 约束        | 默认值            | 说明           |
| ---- | ------------------------ | --------- | ----------- | ----------------- | -------------- |
| 1    | `id`                     | INTEGER   | PRIMARY KEY | AUTOINCREMENT     | 自增主键       |
| 2    | `registration_number`    | TEXT      | NOT NULL    | -                 | 注册号         |
| 3    | `institution_name`       | TEXT      | NOT NULL    | -                 | 机构名称       |
| 4    | `contact_name`           | TEXT      |             | NULL              | 联系人姓名     |
| 5    | `contact_landline`       | TEXT      |             | NULL              | 联系人座机     |
| 6    | `contact_mobile`         | TEXT      |             | NULL              | 联系人手机     |
| 7    | `contact_email`          | TEXT      |             | NULL              | 联系人邮箱     |
| 8    | `contact_postal_address` | TEXT      |             | NULL              | 联系人通讯地址 |
| 9    | `contact_postal_code`    | TEXT      |             | NULL              | 联系人邮政编码 |
| 10   | `created_at`             | TIMESTAMP |             | CURRENT_TIMESTAMP | 创建时间       |
| 11   | `updated_at`             | TIMESTAMP |             | CURRENT_TIMESTAMP | 更新时间       |

---

## 📝 JSON 格式字段详细说明

以下字段存储为 JSON 格式的字符串，需要解析才能使用。所有 JSON 字段都是数组格式（`applicant_name` 和 `inclusion_criteria`、`exclusion_criteria` 为字符串数组，其他为对象数组），可能为空数组 `[]` 或空字符串 `""`。

### 1. primary_endpoints (主要终点)

**字段**: `primary_endpoints`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储主要终点指标及评价时间的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "indicator": "平均动脉压(MAP)",
    "evaluation_time": "输注1小时内",
    "primary_endpoint": "输注1小时内"
  },
  {
    "number": "2",
    "indicator": "心率(HR)",
    "evaluation_time": "输注1小时内",
    "primary_endpoint": "输注1小时内"
  }
]
```

**字段说明**:

| 字段名             | 类型   | 说明         |
| ------------------ | ------ | ------------ |
| `number`           | string | 序号         |
| `indicator`        | string | 指标名称     |
| `evaluation_time`  | string | 评价时间     |
| `primary_endpoint` | string | 主要终点描述 |

---

### 2. secondary_endpoints (次要终点)

**字段**: `secondary_endpoints`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储次要终点指标及评价时间的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "indicator": "手术中动脉血气分析",
    "evaluation_time": "麻醉诱导后药物输注前，输注结束后1小时15分钟",
    "primary_endpoint": "麻醉诱导后药物输注前，输注结束后1小时15分钟"
  },
  {
    "number": "2",
    "indicator": "电解质",
    "evaluation_time": "筛选期，输注后1小时15分钟",
    "primary_endpoint": "筛选期，输注后1小时15分钟"
  }
]
```

**字段说明**:

| 字段名             | 类型   | 说明         |
| ------------------ | ------ | ------------ |
| `number`           | string | 序号         |
| `indicator`        | string | 指标名称     |
| `evaluation_time`  | string | 评价时间     |
| `primary_endpoint` | string | 次要终点描述 |

---

### 3. principal_investigator_info (主要研究者信息)

**字段**: `principal_investigator_info`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储主要研究者的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "name": "吴新民，医学学士",
    "title": "教授",
    "degree": "",
    "phone": "13910616740",
    "email": "xmwu2784@hotmail.com",
    "postal_address": "北京市西城区西什库大街8号",
    "postal_code": "100034",
    "organization_name": "北京大学第一医院"
  }
]
```

**字段说明**:

| 字段名              | 类型   | 说明         |
| ------------------- | ------ | ------------ |
| `number`            | string | 序号         |
| `name`              | string | 姓名         |
| `title`             | string | 职称         |
| `degree`            | string | 学历         |
| `phone`             | string | 电话         |
| `email`             | string | 邮箱         |
| `postal_address`    | string | 通讯地址     |
| `postal_code`       | string | 邮政编码     |
| `organization_name` | string | 所在单位名称 |

---

### 4. participating_institutions_info (参与机构信息)

**字段**: `participating_institutions_info`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储各参加机构的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "organization_name": "复旦大学附属中山医院",
    "principal": "",
    "region": "中国",
    "province": "上海",
    "city": "上海"
  },
  {
    "number": "2",
    "organization_name": "北京大学附属第一医院",
    "principal": "吴新民",
    "region": "中国",
    "province": "北京",
    "city": "北京"
  }
]
```

**字段说明**:

| 字段名              | 类型   | 说明                   |
| ------------------- | ------ | ---------------------- |
| `number`            | string | 序号                   |
| `organization_name` | string | 机构名称               |
| `principal`         | string | 主要研究者（可能为空） |
| `region`            | string | 国家/地区              |
| `province`          | string | 省份                   |
| `city`              | string | 城市                   |

---

### 5. ethics_committee_info (伦理委员会信息)

**字段**: `ethics_committee_info`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储伦理委员会的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "name": "北京大学第一医院临床试验伦理委员会",
    "review_conclusion": "同意",
    "approval_date": "2012-08-22"
  },
  {
    "number": "2",
    "name": "北京大学第一医院临床试验伦理委员会",
    "review_conclusion": "同意",
    "approval_date": "2012-10-17"
  }
]
```

**字段说明**:

| 字段名              | 类型   | 说明                                     |
| ------------------- | ------ | ---------------------------------------- |
| `number`            | string | 序号                                     |
| `name`              | string | 伦理委员会名称                           |
| `review_conclusion` | string | 审查结论（如：同意、不同意等，可能为空） |
| `approval_date`     | string | 批准日期（格式：YYYY-MM-DD）             |

---

### 6. test_drug (试验药物)

**字段**: `test_drug`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储试验药物的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "name": "中文通用名:羟乙基淀粉130/0.4醋酸钠林格注射液",
    "usage": "用法用量:规格：500ml。静脉滴注。初始的10～20ml应缓慢输入，并密切观察病人。每日剂量及输注速度应根据病人失血量、血液动力学参数的维持或恢复及稀释效果确定。每日最大剂量按体重50ml/kg。"
  },
  {
    "number": "2",
    "name": "中文通用名:羟乙基淀粉130/0.4醋酸钠林格注射液",
    "usage": "用法用量:注射剂；规格500ml。静脉滴注。初始的10到20ml应缓慢输入，并密切观察病人。每日剂量及输注速度应根据病人失血量、血液动力学参数的维持或恢复及稀释效果确定。每日最大剂量按体重50ml/kg。手术用药。"
  }
]
```

**字段说明**:

| 字段名   | 类型   | 说明                                     |
| -------- | ------ | ---------------------------------------- |
| `number` | string | 序号                                     |
| `name`   | string | 药品名称（中文通用名，可能包含英文名称） |
| `usage`  | string | 用法用量说明                             |

---

### 7. control_drug (对照药物)

**字段**: `control_drug`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储对照药物的详细信息列表

**JSON 结构示例**:

```json
[
  {
    "number": "1",
    "name": "中文通用名:羟乙基淀粉130/0.4氯化钠注射液Hydroxyethyl Starch 130/0.4 and Sodium Chloride Injection",
    "usage": "用法用量:注射剂；规格500ml：30g羟乙基淀粉130/0.4与4.5g氯化钠）。静脉输注；应缓慢输入并密切观察病人，每日剂量及输注速度应根据病人的失血量，血液动力学参数的维持或恢复及稀释效果确定。每日最大剂量按体重50ml/kg。手术用药。"
  }
]
```

**字段说明**:

| 字段名   | 类型   | 说明                                     |
| -------- | ------ | ---------------------------------------- |
| `number` | string | 序号                                     |
| `name`   | string | 药品名称（中文通用名，可能包含英文名称） |
| `usage`  | string | 用法用量说明                             |

---

### 8. inclusion_criteria (纳入标准)

**字段**: `inclusion_criteria`  
**类型**: TEXT (JSON 字符串数组)  
**说明**: 存储纳入标准的列表，每个元素是一个字符串

**JSON 结构示例**:

```json
[
  "择期手术需要静脉补液的全身麻醉患者，预计手术时间>2小时",
  "年龄18～65岁，ASAⅠ～Ⅱ级，性别不限 ；体重指数18-32【体重指数(BMI)=体重（kg）/[身高（m）x 身高（m）]】",
  "病人及家属对本试验目的和意义有充分了解，对本试验药物的主要药理特征及可能发生的反应也基本了解，依从性好，自愿受试，并签署知情同意书"
]
```

**字段说明**:

- 这是一个字符串数组，每个元素代表一条纳入标准
- 可能包含重复的条目

---

### 9. exclusion_criteria (排除标准)

**字段**: `exclusion_criteria`  
**类型**: TEXT (JSON 字符串数组)  
**说明**: 存储排除标准的列表，每个元素是一个字符串

**JSON 结构示例**:

```json
[
  "ASA III 级或III 级以上",
  "已知对羟乙基淀粉过敏",
  "最近3月内参加过其它临床试验",
  "NYHA III-IV 级",
  "丙氨酸氨基转移酶（ALT）、天冬氨酸氨基转移酶（AST）高于正常值范围1.5倍，尿素氮（BUN）、肌酐（Scr）高于正常值范围"
]
```

**字段说明**:

- 这是一个字符串数组，每个元素代表一条排除标准
- 可能包含重复的条目

---

### 10. applicant_name (申请人名称)

**字段**: `applicant_name`  
**类型**: TEXT (JSON 字符串数组)  
**说明**: 存储申请人名称的列表，每个元素是一个字符串

**JSON 结构示例**:

```json
["杭州民生药业有限公司"]
```

或

```json
["北京诺华制药有限公司", "Novartis Pharma AG", "Novartis Pharma Stein AG"]
```

**字段说明**:

- 这是一个字符串数组，每个元素代表一个申请人名称
- 可能包含多个申请人（如多个公司联合申请）

---

### 11. clinical_trial_results_summary (临床试验结果摘要)

**字段**: `clinical_trial_results_summary`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储临床试验结果摘要信息，通常为空数组 `[]`

**JSON 结构示例**:

```json
[]
```

**字段说明**:

- 通常为空数组
- 如果包含数据，可能存储结果摘要的详细信息（具体结构需要根据实际数据确定）

---

### JSON 字段使用说明

1. **解析方式**: 使用 `json.loads()` 或 `orjson.loads()` 将 JSON 字符串解析为 Python 对象

   ```python
   import json
   # 或
   import orjson

   # 解析主要终点
   primary_endpoints = json.loads(data["primary_endpoints"]) if data["primary_endpoints"] else []

   # 遍历数组
   for endpoint in primary_endpoints:
       print(endpoint["indicator"], endpoint["evaluation_time"])
   ```

2. **空值处理**:
   - 如果字段为空字符串 `""`，应视为空数组 `[]`
   - 如果字段为 `NULL`，应视为空数组 `[]`

3. **数据验证**:
   - 解析前应检查字段是否为空
   - 解析后应验证 JSON 格式是否正确
   - 访问数组元素前应检查数组长度

4. **查询示例**:
   ```sql
   -- 查询包含主要终点数据的记录
   SELECT registration_number, primary_endpoints
   FROM cde_trials
   WHERE primary_endpoints IS NOT NULL AND primary_endpoints != '';
   ```

---

## 💻 SQL 创建语句

```sql
CREATE TABLE IF NOT EXISTS cde_trials (
    registration_number TEXT PRIMARY KEY,
    first_public_info_date TEXT,
    related_registration_number TEXT,
    drug_name TEXT,
    former_name TEXT,
    drug_type TEXT,
    acceptance_number TEXT,
    indication TEXT,
    professional_title TEXT,
    popular_title TEXT,
    trial_protocol_number TEXT,
    latest_protocol_version TEXT,
    version_date TEXT,
    combined_medication TEXT,
    applicant_name TEXT,
    contact_name TEXT,
    contact_landline TEXT,
    contact_mobile TEXT,
    contact_email TEXT,
    contact_address TEXT,
    contact_zip_code TEXT,
    trial_purpose TEXT,
    trial_classification TEXT,
    trial_phase TEXT,
    design_type TEXT,
    randomization TEXT,
    blinding TEXT,
    trial_scope TEXT,
    age TEXT,
    gender TEXT,
    healthy_volunteers TEXT,
    inclusion_criteria TEXT,
    exclusion_criteria TEXT,
    test_drug TEXT,
    control_drug TEXT,
    primary_endpoints TEXT,
    secondary_endpoints TEXT,
    data_monitoring_committee TEXT,
    insurance_for_subjects TEXT,
    principal_investigator_info TEXT,
    participating_institutions_info TEXT,
    ethics_committee_info TEXT,
    trial_status TEXT,
    trial_status_desc TEXT,
    target_enrollment_domestic INTEGER,
    target_enrollment_foreign INTEGER,
    current_enrollment_domestic INTEGER,
    current_enrollment_foreign INTEGER,
    total_actual_enrollment_domestic INTEGER,
    total_actual_enrollment_foreign INTEGER,
    target_enrollment TEXT,
    current_enrollment TEXT,
    total_actual_enrollment TEXT,
    first_consent_date_domestic TEXT,
    first_consent_date_foreign TEXT,
    first_enrollment_date_domestic TEXT,
    first_enrollment_date_foreign TEXT,
    completion_date_domestic TEXT,
    completion_date_foreign TEXT,
    clinical_trial_results_summary TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 🔧 相关操作函数

### 创建表

- **函数**: `create_cde_trials_table(db: SQLiteClient)`
- **位置**: `store.py`

### 检查记录是否存在

- **函数**: `cde_trials_exists(db: SQLiteClient, registration_number: str) -> bool`
- **位置**: `store.py`

### 插入或更新数据

- **函数**: `insert_or_replace_cde_trials_data(db: SQLiteClient, data: Dict) -> bool`
- **位置**: `store.py`
- **说明**:
  - 根据 `registration_number` 判断记录是否存在
  - 存在则更新所有字段（除 `registration_number`, `created_at`）
  - 不存在则插入新记录
  - 返回 `True` 表示插入，`False` 表示更新

---

## 📊 使用场景

1. **数据抓取阶段** (`spiders/cde/scraper/`)
   - 从网页抓取临床试验列表信息
   - 解析 HTML 内容提取结构化数据

2. **数据解析阶段** (`spiders/cde/parser/`)
   - 从 HTML 文件解析临床试验详细信息
   - 调用 `insert_or_replace_cde_trials_data()` 插入或更新数据

3. **数据查询**
   - 通过 `registration_number` 查询完整的研究信息

---

## ⚠️ 注意事项

1. **主键唯一性**: `registration_number` 必须唯一，重复插入会更新现有记录
2. **数据类型**: 入组人数相关字段使用 `INTEGER` 类型，其他字段使用 `TEXT` 类型
3. **时间戳**: `created_at` 在插入时设置，`updated_at` 在插入和更新时都会更新
4. **数据完整性**: 插入前应检查 `cde_trials_exists()` 了解记录是否存在
5. **字段分组**: 字段按功能分组（药品信息、联系人、试验设计、受试者、入组人数、时间等），便于理解和使用

---

## 📈 数据特点

- **字段数量**: 62 个字段
- **数据类型**: 主要为 TEXT 类型，入组人数字段为 INTEGER
- **数据来源**: CDE（药品审评中心）官网
- **更新策略**: 根据 `registration_number` 判断，存在则更新，不存在则插入
