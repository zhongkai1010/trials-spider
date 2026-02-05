# ctr_trials_details 表结构说明

## 📋 表概述

**表名**: `ctr_trials_details`

**用途**: 存储中国临床试验注册中心（ChiCTR）的临床试验详细信息

**数据库**: `data/database.db`

**创建位置**: `store.py` - `create_ctr_trials_details_table()`

---

## 📊 表结构

### 基本信息字段

| 序号 | 字段名                   | 数据类型 | 约束                     | 默认值 | 说明                 |
| ---- | ------------------------ | -------- | ------------------------ | ------ | -------------------- |
| 1    | `registration_number`    | TEXT     | PRIMARY KEY, FOREIGN KEY | -      | 注册号（主键，外键） |
| 2    | `last_refreshed_date`    | TEXT     |                          | NULL   | 最后刷新日期         |
| 3    | `registration_date`      | TEXT     |                          | NULL   | 注册日期             |
| 4    | `registration_status`    | TEXT     |                          | NULL   | 注册状态             |
| 5    | `registration_status_en` | TEXT     |                          | NULL   | 注册状态（英文）     |

### 标题相关字段

| 序号 | 字段名                | 数据类型 | 约束 | 默认值 | 说明             |
| ---- | --------------------- | -------- | ---- | ------ | ---------------- |
| 6    | `public_title`        | TEXT     |      | NULL   | 公开标题         |
| 7    | `public_title_en`     | TEXT     |      | NULL   | 公开标题（英文） |
| 8    | `english_acronym`     | TEXT     |      | NULL   | 英文缩写         |
| 9    | `english_acronym_en`  | TEXT     |      | NULL   | 英文缩写（英文） |
| 10   | `scientific_title`    | TEXT     |      | NULL   | 科学标题         |
| 11   | `scientific_title_en` | TEXT     |      | NULL   | 科学标题（英文） |
| 12   | `study_subject_id`    | TEXT     |      | NULL   | 研究主题 ID      |

### 申请人信息字段

| 序号 | 字段名                     | 数据类型 | 约束 | 默认值 | 说明               |
| ---- | -------------------------- | -------- | ---- | ------ | ------------------ |
| 13   | `applicant`                | TEXT     |      | NULL   | 申请人             |
| 14   | `applicant_en`             | TEXT     |      | NULL   | 申请人（英文）     |
| 15   | `applicant_phone`          | TEXT     |      | NULL   | 申请人电话         |
| 16   | `applicant_fax`            | TEXT     |      | NULL   | 申请人传真         |
| 17   | `applicant_email`          | TEXT     |      | NULL   | 申请人邮箱         |
| 18   | `applicant_website`        | TEXT     |      | NULL   | 申请人网站         |
| 19   | `applicant_address`        | TEXT     |      | NULL   | 申请人地址         |
| 20   | `applicant_address_en`     | TEXT     |      | NULL   | 申请人地址（英文） |
| 21   | `applicant_postcode`       | TEXT     |      | NULL   | 申请人邮编         |
| 22   | `applicant_institution`    | TEXT     |      | NULL   | 申请人机构         |
| 23   | `applicant_institution_en` | TEXT     |      | NULL   | 申请人机构（英文） |

### 研究负责人信息字段

| 序号 | 字段名                    | 数据类型 | 约束 | 默认值 | 说明                   |
| ---- | ------------------------- | -------- | ---- | ------ | ---------------------- |
| 24   | `study_leader`            | TEXT     |      | NULL   | 研究负责人             |
| 25   | `study_leader_en`         | TEXT     |      | NULL   | 研究负责人（英文）     |
| 26   | `study_leader_phone`      | TEXT     |      | NULL   | 研究负责人电话         |
| 27   | `study_leader_fax`        | TEXT     |      | NULL   | 研究负责人传真         |
| 28   | `study_leader_email`      | TEXT     |      | NULL   | 研究负责人邮箱         |
| 29   | `study_leader_website`    | TEXT     |      | NULL   | 研究负责人网站         |
| 30   | `study_leader_address`    | TEXT     |      | NULL   | 研究负责人地址         |
| 31   | `study_leader_address_en` | TEXT     |      | NULL   | 研究负责人地址（英文） |
| 32   | `study_leader_postcode`   | TEXT     |      | NULL   | 研究负责人邮编         |
| 33   | `leader_affiliation`      | TEXT     |      | NULL   | 负责人单位             |
| 34   | `leader_affiliation_en`   | TEXT     |      | NULL   | 负责人单位（英文）     |

### 伦理委员会信息字段

| 序号 | 字段名                               | 数据类型 | 约束 | 默认值 | 说明                       |
| ---- | ------------------------------------ | -------- | ---- | ------ | -------------------------- |
| 35   | `ethic_committee_approved`           | TEXT     |      | NULL   | 伦理委员会批准             |
| 36   | `ethic_committee_approved_en`        | TEXT     |      | NULL   | 伦理委员会批准（英文）     |
| 37   | `ethic_committee_no`                 | TEXT     |      | NULL   | 伦理委员会编号             |
| 38   | `ethic_committee_file`               | TEXT     |      | NULL   | 伦理委员会文件             |
| 39   | `ethic_committee_name`               | TEXT     |      | NULL   | 伦理委员会名称             |
| 40   | `ethic_committee_name_en`            | TEXT     |      | NULL   | 伦理委员会名称（英文）     |
| 41   | `ethic_committee_approval_date`      | TEXT     |      | NULL   | 伦理委员会批准日期         |
| 42   | `ethic_committee_contact_name`       | TEXT     |      | NULL   | 伦理委员会联系人           |
| 43   | `ethic_committee_contact_name_en`    | TEXT     |      | NULL   | 伦理委员会联系人（英文）   |
| 44   | `ethic_committee_contact_address`    | TEXT     |      | NULL   | 伦理委员会联系地址         |
| 45   | `ethic_committee_contact_address_en` | TEXT     |      | NULL   | 伦理委员会联系地址（英文） |
| 46   | `ethic_committee_contact_phone`      | TEXT     |      | NULL   | 伦理委员会联系电话         |
| 47   | `ethic_committee_contact_email`      | TEXT     |      | NULL   | 伦理委员会联系邮箱         |

### 赞助商和资金来源字段

| 序号 | 字段名                       | 数据类型 | 约束 | 默认值 | 说明                   |
| ---- | ---------------------------- | -------- | ---- | ------ | ---------------------- |
| 48   | `primary_sponsor`            | TEXT     |      | NULL   | 主要赞助商             |
| 49   | `primary_sponsor_en`         | TEXT     |      | NULL   | 主要赞助商（英文）     |
| 50   | `primary_sponsor_address`    | TEXT     |      | NULL   | 主要赞助商地址         |
| 51   | `primary_sponsor_address_en` | TEXT     |      | NULL   | 主要赞助商地址（英文） |
| 52   | `secondary_sponsor`          | TEXT     |      | NULL   | 次要赞助商             |
| 53   | `funding_source`             | TEXT     |      | NULL   | 资金来源               |
| 54   | `funding_source_en`          | TEXT     |      | NULL   | 资金来源（英文）       |

### 研究相关信息字段

| 序号 | 字段名                     | 数据类型 | 约束 | 默认值 | 说明                 |
| ---- | -------------------------- | -------- | ---- | ------ | -------------------- |
| 55   | `target_disease`           | TEXT     |      | NULL   | 目标疾病             |
| 56   | `target_disease_en`        | TEXT     |      | NULL   | 目标疾病（英文）     |
| 57   | `target_disease_code`      | TEXT     |      | NULL   | 目标疾病代码         |
| 58   | `target_disease_code_en`   | TEXT     |      | NULL   | 目标疾病代码（英文） |
| 59   | `study_type`               | TEXT     |      | NULL   | 研究类型             |
| 60   | `study_type_en`            | TEXT     |      | NULL   | 研究类型（英文）     |
| 61   | `study_phase`              | TEXT     |      | NULL   | 研究阶段             |
| 62   | `study_phase_en`           | TEXT     |      | NULL   | 研究阶段（英文）     |
| 63   | `study_design`             | TEXT     |      | NULL   | 研究设计             |
| 64   | `study_design_en`          | TEXT     |      | NULL   | 研究设计（英文）     |
| 65   | `study_objectives`         | TEXT     |      | NULL   | 研究目标             |
| 66   | `study_objectives_en`      | TEXT     |      | NULL   | 研究目标（英文）     |
| 67   | `treatment_description`    | TEXT     |      | NULL   | 治疗描述             |
| 68   | `treatment_description_en` | TEXT     |      | NULL   | 治疗描述（英文）     |
| 69   | `inclusion_criteria`       | TEXT     |      | NULL   | 纳入标准             |
| 70   | `inclusion_criteria_en`    | TEXT     |      | NULL   | 纳入标准（英文）     |
| 71   | `exclusion_criteria`       | TEXT     |      | NULL   | 排除标准             |
| 72   | `exclusion_criteria_en`    | TEXT     |      | NULL   | 排除标准（英文）     |

### 时间相关字段

| 序号 | 字段名                       | 数据类型 | 约束 | 默认值 | 说明             |
| ---- | ---------------------------- | -------- | ---- | ------ | ---------------- |
| 73   | `study_execution_start_time` | TEXT     |      | NULL   | 研究执行开始时间 |
| 74   | `study_execution_end_time`   | TEXT     |      | NULL   | 研究执行结束时间 |
| 75   | `recruiting_start_time`      | TEXT     |      | NULL   | 招募开始时间     |
| 76   | `recruiting_end_time`        | TEXT     |      | NULL   | 招募结束时间     |

### JSON 格式字段

| 序号 | 字段名                  | 数据类型 | 约束 | 默认值 | 说明                  |
| ---- | ----------------------- | -------- | ---- | ------ | --------------------- |
| 77   | `interventions`         | TEXT     |      | NULL   | 干预措施（JSON 格式） |
| 78   | `recruitment_locations` | TEXT     |      | NULL   | 招募地点（JSON 格式） |
| 79   | `outcomes`              | TEXT     |      | NULL   | 结果（JSON 格式）     |
| 80   | `sample_collection`     | TEXT     |      | NULL   | 样本收集（JSON 格式） |

### 其他研究信息字段

| 序号 | 字段名                    | 数据类型 | 约束 | 默认值 | 说明                     |
| ---- | ------------------------- | -------- | ---- | ------ | ------------------------ |
| 81   | `recruiting_status`       | TEXT     |      | NULL   | 招募状态                 |
| 82   | `recruiting_status_en`    | TEXT     |      | NULL   | 招募状态（英文）         |
| 83   | `participant_age`         | TEXT     |      | NULL   | 参与者年龄               |
| 84   | `gender`                  | TEXT     |      | NULL   | 性别                     |
| 85   | `randomization_method`    | TEXT     |      | NULL   | 随机化方法               |
| 86   | `randomization_method_en` | TEXT     |      | NULL   | 随机化方法（英文）       |
| 87   | `result_publication`      | TEXT     |      | NULL   | 结果发布                 |
| 88   | `blinding`                | TEXT     |      | NULL   | 盲法                     |
| 89   | `blinding_en`             | TEXT     |      | NULL   | 盲法（英文）             |
| 90   | `final_results`           | TEXT     |      | NULL   | 最终结果                 |
| 91   | `final_results_en`        | TEXT     |      | NULL   | 最终结果（英文）         |
| 92   | `ipd_sharing`             | TEXT     |      | NULL   | 个人数据共享             |
| 93   | `ipd_sharing_method`      | TEXT     |      | NULL   | 个人数据共享方法         |
| 94   | `ipd_sharing_method_en`   | TEXT     |      | NULL   | 个人数据共享方法（英文） |
| 95   | `data_management`         | TEXT     |      | NULL   | 数据管理                 |
| 96   | `data_management_en`      | TEXT     |      | NULL   | 数据管理（英文）         |
| 97   | `safety_committee`        | TEXT     |      | NULL   | 安全委员会               |
| 98   | `safety_committee_en`     | TEXT     |      | NULL   | 安全委员会（英文）       |

### 时间戳字段

| 序号 | 字段名       | 数据类型  | 约束 | 默认值            | 说明         |
| ---- | ------------ | --------- | ---- | ----------------- | ------------ |
| 99   | `is_parsed`  | INTEGER   |      | 0                 | 是否已解析（0=未解析，1=已解析） |
| 100  | `created_at` | TIMESTAMP |      | CURRENT_TIMESTAMP | 记录创建时间 |
| 101  | `updated_at` | TIMESTAMP |      | CURRENT_TIMESTAMP | 记录更新时间 |

---

## 🔑 主键和外键

### 主键

- **主键字段**: `registration_number`
- **类型**: TEXT
- **说明**: 唯一标识一个临床试验注册号

### 外键

- **外键字段**: `registration_number`
- **引用表**: `ctr_trials`
- **引用字段**: `ctr_trials.registration_number`
- **说明**: 外键关联，确保详细信息记录与基本信息记录对应

---

## 💻 SQL 创建语句

```sql
CREATE TABLE IF NOT EXISTS ctr_trials_details (
    registration_number TEXT PRIMARY KEY,
    last_refreshed_date TEXT,
    registration_date TEXT,
    registration_status TEXT,
    registration_status_en TEXT,
    public_title TEXT,
    public_title_en TEXT,
    english_acronym TEXT,
    english_acronym_en TEXT,
    scientific_title TEXT,
    scientific_title_en TEXT,
    study_subject_id TEXT,
    applicant TEXT,
    applicant_en TEXT,
    study_leader TEXT,
    study_leader_en TEXT,
    applicant_phone TEXT,
    study_leader_phone TEXT,
    applicant_fax TEXT,
    study_leader_fax TEXT,
    applicant_email TEXT,
    study_leader_email TEXT,
    applicant_website TEXT,
    study_leader_website TEXT,
    applicant_address TEXT,
    applicant_address_en TEXT,
    study_leader_address TEXT,
    study_leader_address_en TEXT,
    applicant_postcode TEXT,
    study_leader_postcode TEXT,
    applicant_institution TEXT,
    applicant_institution_en TEXT,
    leader_affiliation TEXT,
    leader_affiliation_en TEXT,
    ethic_committee_approved TEXT,
    ethic_committee_approved_en TEXT,
    ethic_committee_no TEXT,
    ethic_committee_file TEXT,
    ethic_committee_name TEXT,
    ethic_committee_name_en TEXT,
    ethic_committee_approval_date TEXT,
    ethic_committee_contact_name TEXT,
    ethic_committee_contact_name_en TEXT,
    ethic_committee_contact_address TEXT,
    ethic_committee_contact_address_en TEXT,
    ethic_committee_contact_phone TEXT,
    ethic_committee_contact_email TEXT,
    primary_sponsor TEXT,
    primary_sponsor_en TEXT,
    primary_sponsor_address TEXT,
    primary_sponsor_address_en TEXT,
    secondary_sponsor TEXT,
    funding_source TEXT,
    funding_source_en TEXT,
    target_disease TEXT,
    target_disease_en TEXT,
    target_disease_code TEXT,
    target_disease_code_en TEXT,
    study_type TEXT,
    study_type_en TEXT,
    study_phase TEXT,
    study_phase_en TEXT,
    study_design TEXT,
    study_design_en TEXT,
    study_objectives TEXT,
    study_objectives_en TEXT,
    treatment_description TEXT,
    treatment_description_en TEXT,
    inclusion_criteria TEXT,
    inclusion_criteria_en TEXT,
    exclusion_criteria TEXT,
    exclusion_criteria_en TEXT,
    study_execution_start_time TEXT,
    study_execution_end_time TEXT,
    recruiting_start_time TEXT,
    recruiting_end_time TEXT,
    interventions TEXT,
    recruitment_locations TEXT,
    outcomes TEXT,
    sample_collection TEXT,
    recruiting_status TEXT,
    recruiting_status_en TEXT,
    participant_age TEXT,
    gender TEXT,
    randomization_method TEXT,
    randomization_method_en TEXT,
    result_publication TEXT,
    blinding TEXT,
    blinding_en TEXT,
    final_results TEXT,
    final_results_en TEXT,
    ipd_sharing TEXT,
    ipd_sharing_method TEXT,
    ipd_sharing_method_en TEXT,
    data_management TEXT,
    data_management_en TEXT,
    safety_committee TEXT,
    safety_committee_en TEXT,
    is_parsed INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (registration_number) REFERENCES ctr_trials(registration_number)
);
```

---

## 🔗 表关系

### 关联表: `ctr_trials`

- **关系**: 一对一双向关联
- **外键**: `ctr_trials_details.registration_number` → `ctr_trials.registration_number`
- **说明**: 一个 `ctr_trials` 记录对应一个 `ctr_trials_details` 详细记录
- **数据完整性**: 外键约束确保详细信息记录必须对应一个存在的基本信息记录

---

## 📝 字段详细说明

### JSON 格式字段

以下字段存储 JSON 格式的数据，需要解析才能使用。所有 JSON 字段都是数组格式，可能为空数组 `[]` 或空字符串 `""`。

#### 1. interventions (干预措施)

**字段**: `interventions`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储干预措施的详细信息列表，每个元素代表一个干预组

**JSON 结构示例**:

```json
[
  {
    "group": "试验组",
    "group_en": "Experimental Group",
    "sample_size": "100",
    "intervention": "药物治疗",
    "intervention_en": "Drug Treatment",
    "intervention_code": "C001"
  },
  {
    "group": "对照组",
    "group_en": "Control Group",
    "sample_size": "100",
    "intervention": "安慰剂",
    "intervention_en": "Placebo",
    "intervention_code": "C002"
  }
]
```

**字段说明**:

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `group` | string | 组别名称（中文） |
| `group_en` | string | 组别名称（英文） |
| `sample_size` | string | 样本量 |
| `intervention` | string | 干预措施描述（中文） |
| `intervention_en` | string | 干预措施描述（英文） |
| `intervention_code` | string | 干预措施代码 |

---

#### 2. recruitment_locations (招募地点)

**字段**: `recruitment_locations`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储研究实施地点（招募地点）的详细信息列表，每个元素代表一个招募地点

**JSON 结构示例**:

```json
[
  {
    "country": "中国",
    "country_en": "China",
    "province": "北京市",
    "province_en": "Beijing",
    "city": "北京市",
    "city_en": "Beijing",
    "level": "三级",
    "level_en": "Tertiary",
    "institution_hospital": "XX医院",
    "institution_hospital_en": "XX Hospital"
  },
  {
    "country": "中国",
    "country_en": "China",
    "province": "上海市",
    "province_en": "Shanghai",
    "city": "上海市",
    "city_en": "Shanghai",
    "level": "三级",
    "level_en": "Tertiary",
    "institution_hospital": "YY医院",
    "institution_hospital_en": "YY Hospital"
  }
]
```

**字段说明**:

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `country` | string | 国家（中文） |
| `country_en` | string | 国家（英文） |
| `province` | string | 省份（中文） |
| `province_en` | string | 省份（英文） |
| `city` | string | 城市（中文） |
| `city_en` | string | 城市（英文） |
| `level` | string | 医院级别（中文） |
| `level_en` | string | 医院级别（英文） |
| `institution_hospital` | string | 机构/医院名称（中文） |
| `institution_hospital_en` | string | 机构/医院名称（英文） |

---

#### 3. outcomes (结果/测量指标)

**字段**: `outcomes`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储测量指标的详细信息列表，每个元素代表一个测量指标

**JSON 结构示例**:

```json
[
  {
    "outcome": "主要终点：有效率",
    "outcome_en": "Primary Endpoint: Response Rate",
    "type": "主要终点",
    "type_en": "Primary Endpoint",
    "measure_time_point": "治疗后4周",
    "measure_time_point_en": "4 weeks after treatment",
    "measure_method": "影像学评估",
    "measure_method_en": "Imaging Assessment"
  },
  {
    "outcome": "次要终点：生活质量",
    "outcome_en": "Secondary Endpoint: Quality of Life",
    "type": "次要终点",
    "type_en": "Secondary Endpoint",
    "measure_time_point": "治疗后8周",
    "measure_time_point_en": "8 weeks after treatment",
    "measure_method": "问卷调查",
    "measure_method_en": "Questionnaire"
  }
]
```

**字段说明**:

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `outcome` | string | 结果/指标名称（中文） |
| `outcome_en` | string | 结果/指标名称（英文） |
| `type` | string | 指标类型（中文，如：主要终点、次要终点） |
| `type_en` | string | 指标类型（英文） |
| `measure_time_point` | string | 测量时间点（中文） |
| `measure_time_point_en` | string | 测量时间点（英文） |
| `measure_method` | string | 测量方法（中文） |
| `measure_method_en` | string | 测量方法（英文） |

---

#### 4. sample_collection (样本收集)

**字段**: `sample_collection`  
**类型**: TEXT (JSON 数组字符串)  
**说明**: 存储采集人体标本的详细信息列表，每个元素代表一种样本类型

**JSON 结构示例**:

```json
[
  {
    "sample_name": "血液样本",
    "sample_name_en": "Blood Sample",
    "tissue": "血液",
    "tissue_en": "Blood",
    "fate_of_sample": "用于基因检测",
    "fate_of_sample_en": "For Genetic Testing",
    "note": "采集后立即处理",
    "note_en": "Process immediately after collection"
  },
  {
    "sample_name": "组织样本",
    "sample_name_en": "Tissue Sample",
    "tissue": "肿瘤组织",
    "tissue_en": "Tumor Tissue",
    "fate_of_sample": "用于病理分析",
    "fate_of_sample_en": "For Pathological Analysis",
    "note": "手术时采集",
    "note_en": "Collected during surgery"
  }
]
```

**字段说明**:

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `sample_name` | string | 样本名称（中文） |
| `sample_name_en` | string | 样本名称（英文） |
| `tissue` | string | 组织类型（中文） |
| `tissue_en` | string | 组织类型（英文） |
| `fate_of_sample` | string | 样本用途/去向（中文） |
| `fate_of_sample_en` | string | 样本用途/去向（英文） |
| `note` | string | 备注信息（中文） |
| `note_en` | string | 备注信息（英文） |

---

#### 5. secondary_sponsor (试验主办单位)

**字段**: `secondary_sponsor`  
**类型**: TEXT (JSON 对象字符串)  
**说明**: 存储试验主办单位的详细信息，这是一个单独的对象（不是数组）

**JSON 结构示例**:

```json
{
  "country": "中国",
  "country_en": "China",
  "province": "北京市",
  "province_en": "Beijing",
  "city": "北京市",
  "city_en": "Beijing",
  "institution_hospital": "XX制药公司",
  "institution_hospital_en": "XX Pharmaceutical Company",
  "address": "北京市XX区XX路XX号",
  "address_en": "XX Road, XX District, Beijing"
}
```

**字段说明**:

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `country` | string | 国家（中文） |
| `country_en` | string | 国家（英文） |
| `province` | string | 省份（中文） |
| `province_en` | string | 省份（英文） |
| `city` | string | 城市（中文） |
| `city_en` | string | 城市（英文） |
| `institution_hospital` | string | 机构/公司名称（中文） |
| `institution_hospital_en` | string | 机构/公司名称（英文） |
| `address` | string | 详细地址（中文） |
| `address_en` | string | 详细地址（英文） |

---

### JSON 字段使用说明

1. **解析方式**: 使用 `json.loads()` 将 JSON 字符串解析为 Python 对象

   ```python
   import json
   
   # 解析干预措施
   interventions = json.loads(data["interventions"]) if data["interventions"] else []
   
   # 遍历数组
   for intervention in interventions:
       print(intervention["group"], intervention["intervention"])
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
   -- 查询包含干预措施数据的记录
   SELECT registration_number, interventions 
   FROM ctr_trials_details 
   WHERE interventions IS NOT NULL AND interventions != '';
   ```

---

### 双语字段

表中包含大量中英双语字段，格式为 `字段名` 和 `字段名_en`：

- 中文字段：存储中文内容
- 英文字段（`_en` 后缀）：存储对应的英文内容

---

## 🔧 相关操作函数

### 创建表

- **函数**: `create_ctr_trials_details_table(db: SQLiteClient)`
- **位置**: `store.py`

### 检查记录是否存在

- **函数**: `ctr_trials_details_exists(db: SQLiteClient, registration_number: str) -> bool`
- **位置**: `store.py`

### 插入或更新数据

- **函数**: `insert_or_replace_ctr_trials_details(db: SQLiteClient, data: dict) -> bool`
- **位置**: `store.py`
- **说明**:
  - 根据 `registration_number` 判断记录是否存在
  - 存在则更新所有字段（除 `registration_number`, `created_at`），并自动设置 `is_parsed = 1`
  - 不存在则插入新记录，并自动设置 `is_parsed = 1`
  - 返回 `True` 表示插入，`False` 表示更新

### 更新解析状态

- **函数**: `update_ctr_trials_details_is_parsed(db: SQLiteClient, registration_number: str, is_parsed: int = 1) -> None`
- **位置**: `store.py`
- **说明**: 更新记录的 `is_parsed` 字段

---

## 📊 使用场景

1. **数据解析阶段** (`spiders/ctr/parser/`)

   - 从 HTML 文件解析临床试验详细信息
   - 调用 `insert_or_replace_ctr_trials_details()` 插入或更新数据
   - 自动设置 `is_parsed = 1` 标记为已解析
   - 更新 `ctr_trials.is_download = 1` 标记为已下载

2. **数据查询**
   - 通过 `registration_number` 查询完整的研究信息
   - 关联 `ctr_trials` 表获取基本信息

---

## ⚠️ 注意事项

1. **外键约束**: `registration_number` 必须存在于 `ctr_trials` 表中
2. **主键唯一性**: `registration_number` 必须唯一，重复插入会更新现有记录
3. **数据完整性**: 插入前应确保对应的 `ctr_trials` 记录已存在
4. **JSON 字段**: `interventions`, `recruitment_locations`, `outcomes`, `sample_collection` 存储 JSON 格式数据，使用时需要解析
5. **时间戳**: `created_at` 在插入时设置，`updated_at` 在插入和更新时都会更新
6. **字段数量**: 表包含 101 个字段，是系统中字段最多的表
7. **解析状态**: `is_parsed` 字段用于追踪数据解析进度（0=未解析，1=已解析）
