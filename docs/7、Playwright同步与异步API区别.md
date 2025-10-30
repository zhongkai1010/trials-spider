# Playwright 同步与异步 API 区别说明

## 📖 目录

- [核心区别](#核心区别)
- [两种 API 对比](#两种api对比)
- [同步 API 详解](#同步-api-详解)
- [异步 API 详解](#异步-api-详解)
- [使用场景建议](#使用场景建议)
- [代码示例对比](#代码示例对比)
- [性能对比](#性能对比)
- [总结](#总结)

---

## 🎯 核心区别

### Playwright 提供的两种 API

Playwright 提供了两种 Python API，用于不同的使用场景：

| 特性         | 同步 API                              | 异步 API                               |
| ------------ | ------------------------------------- | -------------------------------------- |
| **导入方式** | `from playwright.sync_api import ...` | `from playwright.async_api import ...` |
| **启动方式** | `sync_playwright()`                   | `async_playwright()`                   |
| **函数特性** | 普通函数                              | `async/await` 协程函数                 |
| **执行模式** | 阻塞式                                | 非阻塞式                               |
| **适用场景** | 简单脚本、单任务                      | 并发操作、高性能要求                   |
| **学习曲线** | 简单                                  | 需要异步编程知识                       |

---

## 📊 两种 API 对比

### 1. **导入语句**

#### 同步 API

```python
from playwright.sync_api import sync_playwright, Page, Browser

# 使用方式
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto("https://example.com")
    print(page.title())  # 等待页面加载完成并获取标题
    browser.close()
```

#### 异步 API

```python
from playwright.async_api import async_playwright, Page, Browser

# 使用方式
async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto("https://example.com")
        print(await page.title())  # 异步获取标题
        await browser.close()

# 运行异步函数
import asyncio
asyncio.run(main())
```

---

## 🔧 同步 API 详解

### 特点

- ✅ **简单直观**：代码从上到下顺序执行
- ✅ **易于理解**：不需要处理 `async/await`
- ✅ **调试方便**：程序执行流程清晰
- ❌ **性能较低**：单线程执行，无法并发
- ❌ **资源占用**：等待操作时线程被阻塞

### 典型使用场景

1. **简单自动化脚本**
2. **网页内容抓取**
3. **UI 测试**
4. **学习 Playwright 入门**

### 你的项目中的使用

在 `chinadrugtrials/app.py` 中：

```python
from playwright.sync_api import sync_playwright

def process_pages_range(start_page: int, end_page: int, thread_id: int):
    # 在线程中创建独立的 playwright 实例
    with sync_playwright() as playwright:
        browser, context = utils.create_browser_context(playwright)
        # ... 后续处理
```

**说明**：使用同步 API + 多线程实现并发处理。

---

## ⚡ 异步 API 详解

### 特点

- ✅ **高性能**：可以并发执行多个操作
- ✅ **非阻塞**：等待 I/O 时可以处理其他任务
- ✅ **资源高效**：单线程高效利用资源
- ✅ **适合大规模并发**
- ❌ **学习曲线**：需要理解 `async/await`
- ❌ **代码复杂**：异步编程更复杂

### 典型使用场景

1. **大规模并发爬虫**
2. **API 测试**
3. **高负载场景**
4. **需要并发处理多个浏览器实例**

### 示例代码

```python
from playwright.async_api import async_playwright
import asyncio

async def scrape_page(page_num: int):
    """异步抓取单个页面"""
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(f"https://example.com/page/{page_num}")
        title = await page.title()
        await browser.close()
        return title

async def scrape_multiple_pages():
    """并发抓取多个页面"""
    tasks = [scrape_page(i) for i in range(1, 101)]
    results = await asyncio.gather(*tasks)
    return results

# 运行
results = asyncio.run(scrape_multiple_pages())
print(f"抓取了 {len(results)} 个页面")
```

---

## 🎯 使用场景建议

### 使用同步 API 的情况

✅ **适合使用同步 API**：

1. **简单脚本**

   ```python
   # 只需要抓取几个页面
   from playwright.sync_api import sync_playwright

   with sync_playwright() as p:
       browser = p.chromium.launch()
       page = browser.new_page()
       page.goto("https://example.com")
       print(page.content())
   ```

2. **集成到现有同步代码**

   ```python
   # 你的项目已经有同步的多线程逻辑
   from playwright.sync_api import sync_playwright

   with sync_playwright() as playwright:
       # 配合 ThreadPoolExecutor 使用
       pass
   ```

3. **快速原型开发**

   ```python
   # 快速测试和调试
   from playwright.sync_api import sync_playwright

   with sync_playwright() as p:
       # 简单测试代码
       pass
   ```

### 使用异步 API 的情况

✅ **适合使用异步 API**：

1. **高并发爬虫**

   ```python
   # 需要同时处理成百上千个页面
   async def scrape_hundreds_pages():
       tasks = [scrape_page(i) for i in range(1, 1000)]
       await asyncio.gather(*tasks)
   ```

2. **API 性能测试**

   ```python
   # 模拟高并发请求
   async def performance_test():
       browsers = [launch_browser() for _ in range(50)]
       await asyncio.gather(*browsers)
   ```

3. **微服务架构**
   ```python
   # FastAPI 或其他异步框架中
   @app.get("/crawl")
   async def crawl_endpoint(url: str):
       async with async_playwright() as p:
           # 处理请求
           pass
   ```

---

## 💻 代码示例对比

### 示例 1：访问单个网页

#### 同步 API

```python
from playwright.sync_api import sync_playwright

def visit_page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto("https://example.com")
        title = page.title()
        browser.close()
        return title

# 调用
title = visit_page()
print(title)
```

#### 异步 API

```python
from playwright.async_api import async_playwright
import asyncio

async def visit_page():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto("https://example.com")
        title = await page.title()
        await browser.close()
        return title

# 调用
title = asyncio.run(visit_page())
print(title)
```

### 示例 2：访问多个网页（并发 vs 顺序）

#### 同步 API - 顺序执行

```python
from playwright.sync_api import sync_playwright

def visit_pages_sync():
    urls = ["https://example.com/1", "https://example.com/2", "https://example.com/3"]
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch()

        for url in urls:
            page = browser.new_page()
            page.goto(url)
            results.append(page.title())
            page.close()

        browser.close()

    return results

# 调用 - 顺序执行，耗时 15 秒（假设每个页面 5 秒）
results = visit_pages_sync()
```

#### 异步 API - 并发执行

```python
from playwright.async_api import async_playwright
import asyncio

async def visit_single_page(url):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(url)
        title = await page.title()
        await browser.close()
        return title

async def visit_pages_async():
    urls = ["https://example.com/1", "https://example.com/2", "https://example.com/3"]

    # 并发执行所有任务
    tasks = [visit_single_page(url) for url in urls]
    results = await asyncio.gather(*tasks)

    return results

# 调用 - 并发执行，耗时约 5 秒
results = asyncio.run(visit_pages_async())
```

**性能差异**：

- 同步 API：15 秒（顺序执行）
- 异步 API：5 秒（并发执行）

---

## 📈 性能对比

### 测试场景：访问 10 个网页

| 指标           | 同步 API   | 异步 API   |
| -------------- | ---------- | ---------- |
| **执行时间**   | ~50 秒     | ~5-10 秒   |
| **CPU 使用率** | 较低       | 较高       |
| **并发能力**   | 无         | 优秀       |
| **资源占用**   | 多线程阻塞 | 单线程高效 |
| **内存使用**   | 较低       | 中等       |

### 测试代码示例

#### 同步 API（慢）

```python
import time
from playwright.sync_api import sync_playwright

def test_sync():
    urls = [f"https://example.com/{i}" for i in range(10)]

    start = time.time()

    with sync_playwright() as p:
        browser = p.chromium.launch()

        for url in urls:
            page = browser.new_page()
            page.goto(url)
            print(f"访问: {url}")
            page.close()

        browser.close()

    print(f"耗时: {time.time() - start:.2f} 秒")
    # 输出: 耗时: 50.23 秒

test_sync()
```

#### 异步 API（快）

```python
import time
import asyncio
from playwright.async_api import async_playwright

async def visit_single_page(url):
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(url)
        print(f"访问: {url}")
        await browser.close()

async def test_async():
    urls = [f"https://example.com/{i}" for i in range(10)]

    start = time.time()

    # 并发执行所有任务
    tasks = [visit_single_page(url) for url in urls]
    await asyncio.gather(*tasks)

    print(f"耗时: {time.time() - start:.2f} 秒")
    # 输出: 耗时: 8.45 秒

asyncio.run(test_async())
```

---

## 🔄 混合使用场景

### 在同步代码中运行异步函数

```python
import asyncio
from playwright.async_api import async_playwright

# 异步函数
async def async_operation():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        # ... 异步操作

# 在同步代码中调用
def sync_function():
    # 运行异步函数
    result = asyncio.run(async_operation())
    return result

# 调用
sync_function()
```

### 在异步框架中使用同步 API（不推荐）

```python
# 在异步框架中使用同步 API 会导致阻塞
import asyncio
from playwright.sync_api import sync_playwright

async def bad_practice():
    # 这会阻塞整个异步事件循环
    with sync_playwright() as p:
        # 不推荐！
        pass
```

---

## 💡 最佳实践

### 1. **选择合适的 API**

```python
# ✅ 正确：简单任务用同步 API
def simple_task():
    with sync_playwright() as p:
        # 简单操作
        pass

# ✅ 正确：高并发任务用异步 API
async def high_concurrency():
    tasks = [task() for _ in range(100)]
    await asyncio.gather(*tasks)
```

### 2. **不要混用**

```python
# ❌ 错误：不要混用同步和异步
from playwright.sync_api import sync_playwright
from playwright.async_api import async_playwright

# 选择一种并坚持使用
```

### 3. **性能优化**

```python
# ✅ 异步 API 中重复使用浏览器实例
async def efficient_async():
    async with async_playwright() as p:
        browser = await p.chromium.launch()

        # 创建多个页面共享浏览器
        for url in urls:
            page = await browser.new_page()
            await page.goto(url)
            await page.close()

        await browser.close()
```

---

## 📚 总结

### 快速决策指南

| 你需要                 | 选择     |
| ---------------------- | -------- |
| **简单脚本，少量任务** | 同步 API |
| **学习 Playwright**    | 同步 API |
| **现有代码是同步的**   | 同步 API |
| **高并发爬虫**         | 异步 API |
| **大量页面抓取**       | 异步 API |
| **API 性能测试**       | 异步 API |
| **需要最快速度**       | 异步 API |

### 关键要点

1. **同步 API** (`sync_api`)

   - 导入：`from playwright.sync_api import sync_playwright`
   - 启动：`sync_playwright()`
   - 特点：简单、直观、阻塞
   - 适合：简单脚本、学习入门

2. **异步 API** (`async_api`)

   - 导入：`from playwright.async_api import async_playwright`
   - 启动：`async_playwright()`
   - 特点：高性能、非阻塞、并发
   - 适合：高并发场景、生产环境

3. **性能差异**

   - 同步：顺序执行，较慢
   - 异步：并发执行，更快

4. **你的项目**
   - 当前使用：同步 API + 多线程
   - 建议：如果追求更高性能，可考虑迁移到异步 API

---

## 📖 相关文档

- [Playwright 官方文档](https://playwright.dev/python/)
- [异步编程指南](https://playwright.dev/python/docs/async)
- [API 参考](https://playwright.dev/python/docs/api/class-playwright)

---

## ❓ 常见问题

### Q1: 可以同时使用两种 API 吗？

**A:** 不推荐。虽然技术上可行，但会导致代码混乱和性能问题。选择一个并坚持使用。

### Q2: 异步 API 是否更难学习？

**A:** 是的。需要理解 `async/await` 和协程的概念。如果你不熟悉异步编程，可以先从同步 API 开始。

### Q3: 什么时候应该从同步迁移到异步？

**A:** 当你需要处理大量并发任务，或者性能成为瓶颈时。

### Q4: 异步 API 性能真的更好吗？

**A:** 是的。异步 API 可以并发处理多个任务，而同步 API 必须顺序执行。在高并发场景下，性能差异非常明显。

---

**最后更新**: 2024-12-26
