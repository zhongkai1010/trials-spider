---
name: spider-trials-python-code-style
description: Enforce Python code style rules (docstrings, parameter docs, region blocks) in spider-trials.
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

## 适用范围
- `apps/institution/utils/name_*.py` 等“名称清洗/规范化工具”类文件
- 其它需要统一代码可读性的 Python 工具函数/模块

