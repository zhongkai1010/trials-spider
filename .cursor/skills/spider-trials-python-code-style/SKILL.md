---
name: spider-trials-python-code-style
description: Enforce Python code style rules (docstrings, parameter docs, region blocks, flat control flow) in spider-trials.
---

# spider-trials Python 代码规范 Skill

用于约束该仓库中 Python 工具函数/模块的代码写法，重点提升可读性与一致性。

## 必须遵守

1. 函数必须有注释/文档字符串
   - 每个 `def`（尤其是对外调用的工具函数、清洗函数、数据库/名称处理函数）都应有 docstring。
   - docstring 至少包含：函数职责说明、参数/返回值说明（如适用）。

2. 参数必须加注释
   - docstring 里应使用 `Args:`（或同等结构）逐个解释每个参数含义、类型/范围（如适用）。
   - 如果参数是可选项（`Optional[...]` / `None` 可用），需说明 `None` 的语义。

3. 函数内部步骤过多：使用 `# region/# endregion` 分块注释
   - 当函数内部逻辑超过 3-5 步、或包含多个相互独立的处理阶段时，优先使用：
     - `# region 步骤X: ...`
     - `# endregion`
   - 每个 region 的第一句要说明该步骤的目标/输入/输出（简短即可）。

4. return 表达式保持“可读的最后一步”
   - 返回值计算建议分两步：先算 `result`（或关键中间变量），最后统一 `return result.strip()` / `return result`。
   - `return` 行不建议直接套一长串嵌套调用，除非该调用本身非常短且语义明确。

5. 条件与分支：避免多层 `if` 嵌套
   - **目标**：在业务主流程、循环体、对外入口函数中，**尽量只保留一层** `if` / `elif` / `else`（或与 `for` 并列的同一缩进层级），避免 `if` 里再套多层 `if`。
   - **优先手段**（可组合使用）：
     - **卫语句 / 早返回**：先处理无效输入、空值、可跳过的情形，`return` / `continue` 退出，减少后续缩进。
     - **扁平分支**：用 `if` / `elif` / `else` 表达互斥阶段，而不是把下一阶段塞进上一阶段的 `else` 深处。
     - **含义合并**：互斥条件可写成 `if a: ... elif b: ... else: ...`，避免 `if a:` 下再写 `if b:`。
   - **辅助函数**：当一段逻辑需要多步校验或多层判断才能得出结论时，**抽到私有辅助函数**（模块级 `_do_xxx` / `_parse_xxx` 或短小闭包），在辅助函数内部可用早返回 flatten 嵌套；主流程只保留一次函数调用与简单分支。
   - **命名**：辅助函数名应说明意图（例如 `_apply_standard_match`、`_region_fallback_stats`），避免 `_helper1` 这类无信息名称。
   - **边界**：不要为了“零嵌套”强行把无关逻辑拆散；通常 **主流程一层 + 私有函数内可再用早返回** 即可。

## 参考写法（示例）

```python
def clean_xxx_name(text: str | None) -> str:
    """清洗 xxx 名称。

    Args:
        text: 原始名称文本；为 None 时返回空字符串。

    Returns:
        清洗后的名称（无首尾空白）。
    """
    # region 1. 基础校验
    s = (text or "").strip()
    if not s:
        return ""
    # endregion

    # region 2. 多步处理
    result = s
    result = some_step(result)
    result = another_step(result)
    # endregion

    return result.strip()
```

### 控制流扁平化（示例）

不推荐（主流程内多层嵌套）：

```python
if not matched:
    if region_json is not None:
        if not address:
            if parse_province(...):
                if parse_city(...):
                    if parse_district(...):
                        update(...)
```

推荐：主流程一层分支 + 细节进辅助函数（辅助函数内用早返回）：

```python
if matched:
    stats["processed"] += 1
elif region_json is None:
    stats["skipped"] += 1
else:
    count_processed, outcome = _region_fallback_stats(db, record_id, row, region_json)
    stats[outcome] += 1
    stats["processed"] += int(count_processed)  # bool 视作 0/1，避免再套一层 if
```

```python
def _region_fallback_stats(...) -> tuple[bool, Literal["updated", "skipped"]]:
    if not record_address:
        ok = _try_hierarchy_region(...)
        return (False, "updated" if ok else "skipped")
    parsed_province, parsed_city, parsed_district = parse_address_with_region_json(...)
    if not (parsed_province or parsed_city or parsed_district):
        return (True, "skipped")
    update_location_fields(...)
    return (True, "updated")
```

## 适用范围
- `apps/institution/utils/name_*.py` 等“名称清洗/规范化工具”类文件
- 其它需要统一代码可读性的 Python 工具函数/模块

