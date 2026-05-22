## Workers 目录优化建议

基于对 `apps/cde/workers` 的深入分析，提出以下分层优化建议：

***

### 一、架构层面优化

#### 1. 提取通用 Worker 基类

**问题**：16 个 Worker 存在大量重复代码（进度条、浏览器重启逻辑、分页循环）

**方案**：创建 `BaseWorker` 基类封装通用逻辑

```python
# apps/cde/workers/base.py（新建）
class BaseWorker:
    """Worker 基类，封装通用逻辑"""
    
    def __init__(self, config, logger):
        self.config = config
        self.logger = logger
    
    def _validate_config(self):
        """统一配置校验"""
        if not getattr(self.config, "target_url", "").strip():
            self.logger.warning("target_url 未配置")
            return False
        return True
    
    def _create_progress_bar(self, total, thread_id=1):
        """统一创建进度条"""
        return create_tqdm(
            total=total,
            desc=f"线程{thread_id} [处理中]",
            unit="页",
            position=thread_id - 1,
            leave=True,
        )
    
    def _handle_browser_error(self, exc, thread_id, current_page, restart_count, max_restarts):
        """统一浏览器异常处理"""
        self.logger.error(
            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)",
            thread_id, current_page, exc, restart_count + 1, max_restarts,
            exc_info=True
        )
```

**收益**：单 Worker 代码量减少 40%+

***

#### 2. 统一数据库访问层（Repository 迁移）

**问题**：当前直接使用 `SQLiteClient`，与项目其他模块技术栈不一致

**方案**：将所有 `database/cde_*.py` 迁移至 `databse/repositories/`

| 状态    | 迁移对象                                                                       |
| :---- | :------------------------------------------------------------------------- |
| ✅ 已完成 | `CDEAcceptRepository`, `CDEAcceptReviewRepository`, `CDEDefaultRepository` |
| ⬜ 待迁移 | 剩余 10 个 Repository                                                         |

**参考**：[databse/repositories/cde\_accept.py](file:///d:/projects/trials-spider/databse/repositories/cde_accept.py)

***

### 二、代码复用优化

#### 3. 统一分页抓取模板

**问题**：`task.py` 中分页循环逻辑高度相似

**方案**：提取 `scrape_with_pagination` 装饰器

```python
# apps/cde/utils/pagination.py（新建）
def scrape_with_pagination(scrape_func, write_func):
    """分页抓取装饰器"""
    def wrapper(self, start_page, end_page, *args, **kwargs):
        current_page = start_page
        while current_page < end_page:
            records = scrape_func(current_page, *args, **kwargs)
            write_func(records)
            current_page += 1
    return wrapper
```

***

#### 4. 统一浏览器管理

**问题**：每个 Worker 重复实现浏览器启动/关闭/重启逻辑

**方案**：创建 `BrowserManager` 上下文管理器

```python
# apps/cde/utils/browser_manager.py（新建）
class BrowserManager:
    """浏览器生命周期管理"""
    
    def __init__(self, playwright, config, target_url):
        self.playwright = playwright
        self.config = config
        self.target_url = target_url
        self.browser = self.context = self.page = None
    
    def __enter__(self):
        self.browser, self.context, self.page = restart_browser(
            self.playwright, self.config, self.target_url
        )
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        close_browser(self.browser, self.context)
```

**收益**：简化 `task.py` 中的浏览器管理代码

***

### 三、性能优化

#### 5. 引入异步处理

**问题**：当前同步阻塞式抓取，效率较低

**方案**：使用 `asyncio` + `playwright.async_api`

```python
# 异步版本示例
async def async_task(start_page, end_page, config):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        async with browser.new_context() as context:
            page = await context.new_page()
            for page_num in range(start_page, end_page):
                await page.goto(config.target_url)
                # ... 异步操作
```

**适用场景**：IO 密集型操作（网络请求等待）

***

#### 6. 批量写入优化

**问题**：部分 Worker 逐条写入（如 `6_consultation/task.py` 第 139 行）

**方案**：实现 `batch_size` 配置，累积到一定数量再批量提交

```python
# 优化后的写入逻辑
batch = []
for record in records:
    batch.append(record)
    if len(batch) >= batch_size:
        upsert_batch(db, batch)
        batch = []
if batch:
    upsert_batch(db, batch)
```

**参考**：[6\_consultation/task.py#L137-141](file:///d:/projects/trials-spider/apps/cde/workers/6_consultation/task.py#L137-L141)

***

### 四、可维护性优化

#### 7. 统一配置管理

**问题**：每个 Worker 独立加载配置，配置项分散

**方案**：集中式配置 + Pydantic 模型校验

```python
# apps/cde/config.py（增强）
from pydantic import BaseModel, field_validator

class WorkerConfig(BaseModel):
    target_url: str
    database_path: str
    page_timeout: int = 600000
    max_browser_restarts: int = 5
    
    @field_validator('target_url')
    @classmethod
    def url_must_be_valid(cls, v):
        if not v.strip():
            raise ValueError('target_url 不能为空')
        return v
```

***

#### 8. 标准化日志格式

**问题**：日志输出格式不统一，不利于日志分析

**方案**：统一日志模板

```python
# apps/cde/utils/logging.py（新建）
def log_task_start(logger, thread_id, start_page, end_page):
    logger.info("[线程%d] 开始处理页码范围 [%d, %d)", thread_id, start_page, end_page)

def log_record_count(logger, thread_id, page_num, count):
    logger.debug("[线程%d] 第%d页解析到 %d 条记录", thread_id, page_num, count)

def log_task_complete(logger, thread_id, inserted, skipped, error):
    logger.info("[线程%d] 完成: 插入=%d, 跳过=%d, 错误=%d", thread_id, inserted, skipped, error)
```

***

#### 9. 增强错误处理

**问题**：异常信息不够详细，难以定位问题

**方案**：自定义异常类 + 结构化错误信息

```python
# apps/cde/exceptions.py（新建）
class WorkerError(Exception):
    """Worker 执行异常"""
    def __init__(self, code, message, context=None):
        self.code = code
        self.message = message
        self.context = context or {}
        super().__init__(f"[{code}] {message}")
```

***

### 五、监控与可观测性

#### 10. 增加指标采集

**建议**：集成 Prometheus 客户端或自定义指标收集

```python
# apps/cde/utils/metrics.py（新建）
from prometheus_client import Counter, Histogram

page_requests = Counter('cde_page_requests', '页面请求总数', ['worker', 'status'])
page_latency = Histogram('cde_page_latency', '页面处理耗时(秒)', ['worker'])
record_counts = Counter('cde_record_counts', '记录处理数', ['worker', 'action'])
```

***

### 六、测试覆盖

#### 11. 单元测试覆盖

**建议**：为核心模块编写单元测试

| 模块                  | 测试重点           |
| :------------------ | :------------- |
| `database/cde_*.py` | 数据转换、upsert 逻辑 |
| `utils/page_*.py`   | HTML 解析、数据提取   |
| `workers/*/task.py` | 分页逻辑、异常处理      |

***

### 七、优化优先级建议

| 优先级    | 优化项           | 预期收益      | 实施难度 |
| :----- | :------------ | :-------- | :--- |
| **P0** | Repository 迁移 | 技术栈统一     | 中    |
| **P0** | 提取 BaseWorker | 代码复用率提升   | 低    |
| **P1** | 统一浏览器管理       | 稳定性提升     | 中    |
| **P1** | 批量写入优化        | 性能提升 30%+ | 低    |
| **P2** | 异步化改造         | 吞吐量提升     | 高    |
| **P2** | 指标监控          | 可观测性提升    | 中    |

***

### 八、总结

当前 `workers` 目录的核心问题是**代码重复度高**和**技术栈碎片化**。建议优先完成：

1. **Repository 层迁移**：统一数据库访问方式
2. **BaseWorker 提取**：消除重复代码
3. **配置与日志标准化**：提升可维护性

如需我协助实施任何优化项，请告诉我！
