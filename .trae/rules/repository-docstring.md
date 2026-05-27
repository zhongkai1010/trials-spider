---
alwaysApply: true
scene: repository
---

`databse/repositories` 目录下的 Repository 文件编写规范。

## 函数注解要求

每个 Repository 中所有 **公开方法** 和 **私有辅助方法** 必须有文档字符串（docstring），描述以下内容：

1. **输入参数** — 逐个说明参数含义和约束
2. **返回值** — 说明返回类型和内容
3. **内部逻辑** — 简述函数做了什么，查询了什么表，更新了什么字段

### 格式示例

```python
def count_all_non_manual(self) -> int:
    """统计 is_manual=0 的记录总数.

    查询当前 model 表中 is_manual == 0 的记录数。

    Returns:
        非手动记录总数
    """

def fetch_all_non_manual_range(
    self,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 is_manual=0 的记录.

    Args:
        offset: 偏移量（从 0 开始）
        limit: 每页条数

    Returns:
        字典列表，每条包含 id 和 clean_name 字段
    """

def update_clean_name_and_set_manual(self, record_id: int, clean_name: str) -> None:
    """更新 clean_name 并标记 is_manual=1.

    Args:
        record_id: 记录主键 id
        clean_name: 新的清洗后名称
    """

def build_alias_to_clean_name_map(self) -> Dict[str, str]:
    """构建 alias → clean_name 的映射表.

    遍历所有记录，将 aliases JSON 数组中的每一项
    映射到其 clean_name。

    Returns:
        key 为别名，value 为对应 clean_name 的映射字典
    """
```

## 特别说明

- 函数体只有一行 `return` 或简单 `commit` 也需要写注解
- 注解使用中文，多行描述用句号结束
- 参数名和返回值类型必须与实际代码一致
