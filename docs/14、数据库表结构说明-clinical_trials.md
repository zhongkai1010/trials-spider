# clinical_trials 表结构说明

## 📋 表概述

**表名**: `clinical_trials`

**用途**: 存储药品审评中心（CDE）的临床试验数据

**数据库**: `spiders/cde/data/database.db`

**创建位置**: `spiders/cde/store.py` - `create_clinical_trials_table()`

---

## 📊 表结构

### 基本信息字段

| 序号 | 字段名                        | 数据类型 | 约束        | 默认值 | 说明             |
| ---- | ----------------------------- | -------- | ----------- | ------ | ---------------- |
| 1    | `registration_number`         | TEXT     | PRIMARY KEY | -      | 注册号（主键）   |
| 2    | `first_public_info_date`      | TEXT     |             | NULL   | 首次公开信息日期 |
| 3    | `related_registration_number` | TEXT     |             | NULL   | 相关注册号       |
| 4    | `drug_name`                   | TEXT     |             | NULL   | 药品名称         |
| 5    | `former_name`                 | TEXT     |             | NULL   | 曾用名           |
| 6    | `drug_type`                   | TEXT     |             | NULL   | 药品类型         |
| 7    | `acceptance_number`           | TEXT     |             | NULL   | 受理号           |

### 标题和协议相关字段

| 序号 | 字段名                    | 数据类型 | 约束 | 默认值 | 说明         |
| ---- | ------------------------- | -------- | ---- | ------ | ------------ |
| 8    | `indication`              | TEXT     |      | NULL   | 适应症       |
| 9    | `professional_title`      | TEXT     |      | NULL   | 专业标题     |
| 10   | `popular_title`           | TEXT     |      | NULL   | 通俗标题     |
| 11   | `trial_protocol_number`   | TEXT     |      | NULL   | 试验方案编号 |
| 12   | `latest_protocol_version` | TEXT     |      | NULL   | 最新方案版本 |
| 13   | `version_date`            | TEXT     |      | NULL   | 版本日期     |
| 14   | `combined_medication`     | TEXT     |      | NULL   | 联合用药     |

### 联系人信息字段

| 序号 | 字段名             | 数据类型 | 约束 | 默认值 | 说明       |
| ---- | ------------------ | -------- | ---- | ------ | ---------- |
| 15   | `applicant_name`   | TEXT     |      | NULL   | 申请人名称 |
| 16   | `contact_name`     | TEXT     |      | NULL   | 联系人姓名 |
| 17   | `contact_landline` | TEXT     |      | NULL   | 联系人座机 |
| 18   | `contact_mobile`   | TEXT     |      | NULL   | 联系人手机 |
| 19   | `contact_email`    | TEXT     |      | NULL   | 联系人邮箱 |
| 20   | `contact_address`  | TEXT     |      | NULL   | 联系人地址 |
| 21   | `contact_zip_code` | TEXT     |      | NULL   | 联系人邮编 |

### 试验设计相关字段

| 序号 | 字段名                 | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | ---------------------- | -------- | ---- | ------ | -------- |
| 22   | `trial_purpose`        | TEXT     |      | NULL   | 试验目的 |
| 23   | `trial_classification` | TEXT     |      | NULL   | 试验分类 |
| 24   | `trial_phase`          | TEXT     |      | NULL   | 试验阶段 |
| 25   | `design_type`          | TEXT     |      | NULL   | 设计类型 |
| 26   | `randomization`        | TEXT     |      | NULL   | 随机化   |
| 27   | `blinding`             | TEXT     |      | NULL   | 盲法     |
| 28   | `trial_scope`          | TEXT     |      | NULL   | 试验范围 |

### 受试者相关字段

| 序号 | 字段名               | 数据类型 | 约束 | 默认值 | 说明       |
| ---- | -------------------- | -------- | ---- | ------ | ---------- |
| 29   | `age`                | TEXT     |      | NULL   | 年龄       |
| 30   | `gender`             | TEXT     |      | NULL   | 性别       |
| 31   | `healthy_volunteers` | TEXT     |      | NULL   | 健康志愿者 |
| 32   | `inclusion_criteria` | TEXT     |      | NULL   | 纳入标准   |
| 33   | `exclusion_criteria` | TEXT     |      | NULL   | 排除标准   |

### 试验药物相关字段

| 序号 | 字段名         | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | -------------- | -------- | ---- | ------ | -------- |
| 34   | `test_drug`    | TEXT     |      | NULL   | 试验药物 |
| 35   | `control_drug` | TEXT     |      | NULL   | 对照药物 |

### 终点指标字段

| 序号 | 字段名                | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | --------------------- | -------- | ---- | ------ | -------- |
| 36   | `primary_endpoints`   | TEXT     |      | NULL   | 主要终点 |
| 37   | `secondary_endpoints` | TEXT     |      | NULL   | 次要终点 |

### 管理相关字段

| 序号 | 字段名                            | 数据类型 | 约束 | 默认值 | 说明           |
| ---- | --------------------------------- | -------- | ---- | ------ | -------------- |
| 38   | `data_monitoring_committee`       | TEXT     |      | NULL   | 数据监查委员会 |
| 39   | `insurance_for_subjects`          | TEXT     |      | NULL   | 受试者保险     |
| 40   | `principal_investigator_info`     | TEXT     |      | NULL   | 主要研究者信息 |
| 41   | `participating_institutions_info` | TEXT     |      | NULL   | 参与机构信息   |
| 42   | `ethics_committee_info`           | TEXT     |      | NULL   | 伦理委员会信息 |

### 试验状态字段

| 序号 | 字段名         | 数据类型 | 约束 | 默认值 | 说明     |
| ---- | -------------- | -------- | ---- | ------ | -------- |
| 43   | `trial_status` | TEXT     |      | NULL   | 试验状态 |

### 入组人数字段（国内）

| 序号 | 字段名                             | 数据类型 | 约束 | 默认值 | 说明                   |
| ---- | ---------------------------------- | -------- | ---- | ------ | ---------------------- |
| 44   | `target_enrollment_domestic`       | INTEGER  |      | NULL   | 目标入组人数（国内）   |
| 45   | `current_enrollment_domestic`      | INTEGER  |      | NULL   | 当前入组人数（国内）   |
| 46   | `total_actual_enrollment_domestic` | INTEGER  |      | NULL   | 总实际入组人数（国内） |

### 入组人数字段（国外）

| 序号 | 字段名                            | 数据类型 | 约束 | 默认值 | 说明                   |
| ---- | --------------------------------- | -------- | ---- | ------ | ---------------------- |
| 47   | `target_enrollment_foreign`       | INTEGER  |      | NULL   | 目标入组人数（国外）   |
| 48   | `current_enrollment_foreign`      | INTEGER  |      | NULL   | 当前入组人数（国外）   |
| 49   | `total_actual_enrollment_foreign` | INTEGER  |      | NULL   | 总实际入组人数（国外） |

### 时间相关字段（国内）

| 序号 | 字段名                           | 数据类型 | 约束 | 默认值 | 说明                     |
| ---- | -------------------------------- | -------- | ---- | ------ | ------------------------ |
| 50   | `first_consent_date_domestic`    | TEXT     |      | NULL   | 首次知情同意日期（国内） |
| 51   | `first_enrollment_date_domestic` | TEXT     |      | NULL   | 首次入组日期（国内）     |
| 52   | `completion_date_domestic`       | TEXT     |      | NULL   | 完成日期（国内）         |

### 时间相关字段（国外）

| 序号 | 字段名                          | 数据类型 | 约束 | 默认值 | 说明                     |
| ---- | ------------------------------- | -------- | ---- | ------ | ------------------------ |
| 53   | `first_consent_date_foreign`    | TEXT     |      | NULL   | 首次知情同意日期（国外） |
| 54   | `first_enrollment_date_foreign` | TEXT     |      | NULL   | 首次入组日期（国外）     |
| 55   | `completion_date_foreign`       | TEXT     |      | NULL   | 完成日期（国外）         |

### 结果相关字段

| 序号 | 字段名                           | 数据类型 | 约束 | 默认值 | 说明             |
| ---- | -------------------------------- | -------- | ---- | ------ | ---------------- |
| 56   | `clinical_trial_results_summary` | TEXT     |      | NULL   | 临床试验结果摘要 |

### 时间戳字段

| 序号 | 字段名       | 数据类型  | 约束 | 默认值            | 说明         |
| ---- | ------------ | --------- | ---- | ----------------- | ------------ |
| 57   | `created_at` | TIMESTAMP |      | CURRENT_TIMESTAMP | 记录创建时间 |
| 58   | `updated_at` | TIMESTAMP |      | CURRENT_TIMESTAMP | 记录更新时间 |

---

## 🔑 主键

- **主键字段**: `registration_number`
- **类型**: TEXT
- **说明**: 唯一标识一个临床试验注册号

---

## 📝 字段详细说明

### 1. registration_number (注册号)

- **类型**: TEXT
- **约束**: PRIMARY KEY
- **说明**: 临床试验的唯一注册号，作为主键使用

### 2. first_public_info_date (首次公开信息日期)

- **类型**: TEXT
- **说明**: 信息首次公开的日期

### 3. related_registration_number (相关注册号)

- **类型**: TEXT
- **说明**: 关联的其他注册号

### 4-6. 药品信息字段

- **drug_name** (药品名称): 当前使用的药品名称
- **former_name** (曾用名): 药品的曾用名称
- **drug_type** (药品类型): 药品的分类类型

### 7-14. 协议和标题字段

- **acceptance_number** (受理号): 受理编号
- **indication** (适应症): 药品治疗的适应症
- **professional_title** (专业标题): 专业的试验标题
- **popular_title** (通俗标题): 通俗易懂的标题
- **trial_protocol_number** (试验方案编号): 试验方案的编号
- **latest_protocol_version** (最新方案版本): 最新版本的方案号
- **version_date** (版本日期): 方案版本的日期
- **combined_medication** (联合用药): 联合使用的药物信息

### 15-21. 联系人信息字段

包含申请人和联系人的详细信息：

- **applicant_name** (申请人名称): JSON 数组字符串，存储申请人名称列表
- 姓名、电话（座机/手机）、邮箱、地址、邮编等

### 22-28. 试验设计字段

- **trial_purpose** (试验目的): 试验的主要目的
- **trial_classification** (试验分类): 试验的分类类型
- **trial_phase** (试验阶段): 临床试验的阶段（I/II/III/IV 期）
- **design_type** (设计类型): 试验的设计类型
- **randomization** (随机化): 随机化方法
- **blinding** (盲法): 盲法类型
- **trial_scope** (试验范围): 试验的范围（国内/国际等）

### 29-33. 受试者相关字段

- **age** (年龄): 受试者年龄范围
- **gender** (性别): 受试者性别要求
- **healthy_volunteers** (健康志愿者): 是否包含健康志愿者
- **inclusion_criteria** (纳入标准): 纳入标准描述（JSON 数组字符串）
- **exclusion_criteria** (排除标准): 排除标准描述（JSON 数组字符串）

### 34-35. 试验药物字段（JSON 格式）

- **test_drug** (试验药物): 试验药物的详细信息（JSON 数组字符串）
- **control_drug** (对照药物): 对照药物的详细信息（JSON 数组字符串）

### 36-37. 终点指标字段（JSON 格式）

- **primary_endpoints** (主要终点): 主要终点指标描述（JSON 数组字符串）
- **secondary_endpoints** (次要终点): 次要终点指标描述（JSON 数组字符串）

### 38-42. 管理相关字段

包含数据监查委员会、受试者保险、主要研究者、参与机构、伦理委员会等信息

**注意**: 以下字段存储为 JSON 格式：

- **principal_investigator_info** (主要研究者信息): JSON 数组字符串
- **participating_institutions_info** (参与机构信息): JSON 数组字符串
- **ethics_committee_info** (伦理委员会信息): JSON 数组字符串

### 43. 试验状态

- **trial_status** (试验状态): 当前试验的状态

### 44-49. 入组人数字段

分为国内和国外两组，每组包含：

- **target_enrollment** (目标入组人数): 计划入组人数
- **current_enrollment** (当前入组人数): 当前已入组人数
- **total_actual_enrollment** (总实际入组人数): 实际总入组人数

### 50-55. 时间相关字段

分为国内和国外两组，每组包含：

- **first_consent_date** (首次知情同意日期)
- **first_enrollment_date** (首次入组日期)
- **completion_date** (完成日期)

### 56. 结果摘要（JSON 格式）

- **clinical_trial_results_summary** (临床试验结果摘要): 试验结果的摘要信息（JSON 数组字符串，可能为空数组）

### 57-58. 时间戳字段

- **created_at** (创建时间): 记录首次插入的时间戳
- **updated_at** (更新时间): 记录最后更新的时间戳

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
   FROM clinical_trials
   WHERE primary_endpoints IS NOT NULL AND primary_endpoints != '';
   ```

---

## 💻 SQL 创建语句

```sql
CREATE TABLE IF NOT EXISTS clinical_trials (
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
    target_enrollment_domestic INTEGER,
    target_enrollment_foreign INTEGER,
    current_enrollment_domestic INTEGER,
    current_enrollment_foreign INTEGER,
    total_actual_enrollment_domestic INTEGER,
    total_actual_enrollment_foreign INTEGER,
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

- **函数**: `create_clinical_trials_table(db: SQLiteClient)`
- **位置**: `spiders/cde/store.py`

### 检查记录是否存在

- **函数**: `clinical_trials_exists(db: SQLiteClient, registration_number: str) -> bool`
- **位置**: `spiders/cde/store.py`

### 插入或更新数据

- **函数**: `insert_or_replace_clinical_trials_data(db: SQLiteClient, data: Dict) -> bool`
- **位置**: `spiders/cde/store.py`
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
   - 调用 `insert_or_replace_clinical_trials_data()` 插入或更新数据

3. **数据查询**
   - 通过 `registration_number` 查询完整的研究信息

---

## ⚠️ 注意事项

1. **主键唯一性**: `registration_number` 必须唯一，重复插入会更新现有记录
2. **数据类型**: 入组人数相关字段使用 `INTEGER` 类型，其他字段使用 `TEXT` 类型
3. **时间戳**: `created_at` 在插入时设置，`updated_at` 在插入和更新时都会更新
4. **数据完整性**: 插入前应检查 `clinical_trials_exists()` 了解记录是否存在
5. **字段分组**: 字段按功能分组（药品信息、联系人、试验设计、受试者、入组人数、时间等），便于理解和使用

---

## 📈 数据特点

- **字段数量**: 58 个字段
- **数据类型**: 主要为 TEXT 类型，入组人数字段为 INTEGER
- **数据来源**: CDE（药品审评中心）官网
- **更新策略**: 根据 `registration_number` 判断，存在则更新，不存在则插入
