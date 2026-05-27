---
alwaysApply: true
scene: model
---

`databse/models` 目录下的 ORM Model 文件编写规范。

## 字段排序规则

新增或调整字段时，必须按以下分组顺序排列 `Column` 定义：

| 顺序 | 分组              | 说明                                       | 示例字段                                                             |
| ---- | ----------------- | ------------------------------------------ | -------------------------------------------------------------------- |
| 1    | **主键**          | 自增/主键                                  | `id`                                                                 |
| 2    | **业务主键/名称** | 唯一标识业务的字段                         | `name`, `clean_name`, `registration_number`                          |
| 3    | **分类与关联**    | category、source、third_party_id、关联外键 | `category`, `source`, `third_party_id`                               |
| 4    | **补充信息**      | 地址、联系人、日期等业务附加字段           | `province`, `city`, `address`, `contact_name`, `aliases`, `contacts` |
| 5    | **状态标志**      | is_xxx 类标志位                            | `is_manual`, `is_sync`                                               |
| 6    | **时间戳**        | 创建/更新时间                              | `created_at`, `updated_at`                                           |

## 字段注解要求

每个 `Column` 必须设置 `comment` 参数，描述字段的中文含义：

```python
# 正确
name = Column(String, nullable=False, comment="机构名称")
is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")

# 错误 — 缺少 comment
name = Column(String, nullable=False)
```

## 数据库同步

当新增字段或修改字段（名称、类型）时，必须使用 MCP SQLite 工具同步修改对应的数据库表结构：

1. 先使用 `*_describe_table` 查看当前表结构
2. 使用 `*_write_query` 执行 `ALTER TABLE ... ADD COLUMN` / `DROP COLUMN`
3. 完成后使用 `*_describe_table` 验证变更结果

可用的 MCP 工具前缀：

| 工具前缀                        | 对应数据库            |
| ------------------------------- | --------------------- |
| `mcp-mcp-sqlite-spider-trials_` | 主库 trials-spider.db |
| `mcp-mcp-sqlite-spider-cde_`    | CDE 数据库            |
| `mcp-mcp-sqlite-spider-cfdi_`   | CFDI 数据库           |
| `mcp-mcp-sqlite-spider-ctr_`    | ChiCTR 数据库         |

## 完整示例

```python
class TrialStandardInstitution(BaseModel):
    """标准机构表"""

    __tablename__ = "trials_standard_institution"

    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)

    # 业务主键/名称
    name = Column(String, nullable=False, comment="机构名称")
    clean_name = Column(String, comment="清洗后名称")
    aliases = Column(Text, comment="别名列表")

    # 补充信息
    country = Column(String, comment="国家")
    province = Column(String, comment="省")
    city = Column(String, comment="市")
    district = Column(String, comment="区")
    address = Column(String, comment="地址")

    # 状态标志
    is_manual = Column(Integer, nullable=False, default=0, comment="是否手动录入")
    is_sync = Column(Integer, nullable=False, default=0, comment="是否已同步（0/1）")

    # 时间戳
    created_at = Column(DateTime, server_default=func.current_timestamp(), comment="创建时间")
    updated_at = Column(DateTime, comment="更新时间")
```
