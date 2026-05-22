---
name: "trials-spider-code-style"
description: "trials-spider Python 代码风格规范。约束函数文档字符串、参数说明、控制流扁平化、辅助函数抽取等编码风格。适用于编写或修改任何 apps/* 下的 Python 代码时参考。"
---

# trials-spider Python 代码风格

约束该仓库中 Python 代码的写法，重点提升可读性与一致性。

---

## 一、文档字符串

每个对外调用的函数、类方法都应有 docstring：

```python
def clean_xxx_name(text: str | None) -> str:
    """清洗 xxx 名称。

    Args:
        text: 原始名称文本；为 None 时返回空字符串。

    Returns:
        清洗后的名称（无首尾空白）。
    """
    s = (text or "").strip()
    if not s:
        return ""
    return s
```

**规则**：
- docstring 至少包含：函数职责说明、参数/返回值说明
- `Args:` 逐个解释每个参数含义
- 可选参数（`Optional[...]`）需说明 `None` 的语义

---

## 二、控制流扁平化

主流程中避免多层 `if` 嵌套，优先使用卫语句和辅助函数：

**不推荐**（多层嵌套）：

```python
if not matched:
    if region_json is not None:
        if not address:
            if parse_province(...):
                if parse_city(...):
                    if parse_district(...):
                        update(...)
```

**推荐**（一层分支 + 辅助函数）：

```python
if matched:
    stats["processed"] += 1
elif region_json is None:
    stats["skipped"] += 1
else:
    count_processed, outcome = _region_fallback_stats(db, record_id, row, region_json)
    stats[outcome] += 1
```

辅助函数内部用早返回继续扁平化：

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

**扁平化手段**：
- **卫语句/早返回**：先处理无效输入，`return`/`continue` 退出
- **扁平分支**：用 `if`/`elif`/`else` 表达互斥阶段
- **辅助函数**：复杂逻辑抽到模块级 `_do_xxx`，主流程只保留一次调用

---

## 三、Worker 中的步骤编排

新版 Worker（继承 `BaseWorker`）使用 `with self.step(n, desc)` 替代旧的 `# region` 注释方式：

```python
def _execute_steps(self) -> Dict[str, Any]:
    with self.step(1, "加载配置和初始化"):
        cfg = self.load_config_safe()
        web_url = self.require_str(cfg.web_url, "web_url")

    with self.step(2, "处理数据"):
        try:
            rows = self._parse_data(...)
        except ScrapeError as exc:
            return self.on_step_error(exc)

    with self.step(3, "写入数据库"):
        try:
            inserted, skipped = self._upsert_rows(cfg, rows)
        except DatabaseError as exc:
            return self.on_step_error(exc)

    with self.step(4, "汇总结果", end_division=False):
        self.logger.info("  总数: %d, 成功: %d", len(rows), inserted)

    return self.make_result(len(rows), inserted, skipped, 0)
```

旧版 Worker（`apps/cde`、`apps/cfdi` 等）仍使用 `# region`：

```python
# region 步骤1: 加载配置和初始化

logger.info("步骤1: 加载配置")
...
logger.info("-" * 60)

# endregion

# region 步骤2: 获取总页数

logger.info("步骤2: 获取总页数")
...

# endregion
```

---

## 四、辅助函数抽取

当一段逻辑需要多步校验或多层判断时，抽到私有辅助函数：

```python
def _parse_latest_html(self, download_dir: Path, web_url: str) -> list:
    """解析 download_dir 下最新 HTML 文件。"""
    try:
        html_files = sorted(download_dir.glob("*.html"), key=lambda p: p.name, reverse=True)
        if not html_files:
            return []
        return parse_html_to_list(html_files[0].read_text(encoding="utf-8"), web_url, self.logger)
    except ScrapeError:
        raise
    except Exception as exc:
        raise ScrapeError("解析 HTML 失败", context={...}, cause=exc) from exc
```

**规则**：
- 辅助函数名以 `_` 开头（模块私有），名称说明意图
- 主流程只保留一次函数调用与简单分支
- 辅助函数内部用早返回 flatten 嵌套

---

## 五、return 表达式

返回值计算分两步：先算中间变量，最后统一 return：

```python
def clean_name(text: str | None) -> str:
    s = (text or "").strip()
    if not s:
        return ""

    result = s
    result = result.replace("（", "(").replace("）", ")")
    return result.strip()
```

`return` 行不建议直接套一长串嵌套调用。

---

## 六、注释规范

- 不要写冗余的行内注释，代码应自解释
- 类、方法的 docstring 是唯一的注释形式
- docstring 只需要在公开方法（含 `_execute_steps` 和辅助方法）上写，简单的 `load_config()` 一行委托即可

---

## 适用范围

- `apps/*/utils/` 下的工具函数
- `apps/*/workers/*/run.py` 和 `task.py`
- 其他需要统一可读性的 Python 模块