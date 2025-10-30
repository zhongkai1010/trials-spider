# Playwright 等待和定位器说明

## 📖 目录

- [概述](#概述)
- [等待方法](#等待方法)
  - [wait_for_load_state](#wait_for_load_state-页面加载状态)
  - [wait_for](#wait_for-元素等待)
- [定位器 Locator](#定位器-locator)
  - [定位器基础](#定位器基础)
  - [定位器方法](#定位器方法)
  - [常用选择器](#常用选择器)
- [最佳实践](#最佳实践)
- [常见问题](#常见问题)
- [完整示例](#完整示例)

---

## 📌 概述

Playwright 中的等待和定位是自动化测试的核心概念：

- **等待**：确保元素或页面在操作前已准备好
- **定位器**：用于查找和操作页面元素

### 核心概念对比

| 方法                    | 作用             | 使用场景                     |
| ----------------------- | ---------------- | ---------------------------- |
| `wait_for_load_state()` | 等待页面加载完成 | 页面导航后等待内容加载       |
| `wait_for()`            | 等待元素满足条件 | 等待特定元素出现/消失/可点击 |
| `locator()`             | 查找页面元素     | 查找并操作元素               |

---

## ⏳ 等待方法

### `wait_for_load_state()` - 页面加载状态

#### 作用

等待页面达到特定的加载状态。

#### 语法

```python
# 同步 API
page.wait_for_load_state(state="networkidle", timeout=None)

# 异步 API
await page.wait_for_load_state(state="networkidle", timeout=None)
```

#### 常用状态

##### 1. `"load"` - 加载 DOM 和资源

```python
page.goto("https://example.com")
page.wait_for_load_state("load")
```

- 等待所有资源加载完成（图片、CSS、JS 等）
- **最慢但最完整**

##### 2. `"domcontentloaded"` - DOM 内容加载

```python
page.goto("https://example.com")
page.wait_for_load_state("domcontentloaded")
```

- 只等待 DOM 解析完成
- **最快，适合动态内容**
- 推荐用于快速页面导航

##### 3. `"networkidle"` - 网络空闲

```python
page.goto("https://example.com")
page.wait_for_load_state("networkidle")
```

- 等待网络请求停止（至少 500ms 内无请求）
- **最稳定，适合动态加载内容**
- 推荐用于 SPA（单页应用）

#### 完整示例

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()

    page.goto("https://example.com")

    # 等待 DOM 加载完成
    page.wait_for_load_state("domcontentloaded")
    print("DOM 加载完成")

    # 等待网络空闲
    page.wait_for_load_state("networkidle")
    print("网络空闲")

    browser.close()
```

#### 状态对比

| 状态               | 速度        | 完整性 | 适用场景           |
| ------------------ | ----------- | ------ | ------------------ |
| `domcontentloaded` | ⚡⚡⚡ 最快 | 中等   | 快速页面、静态内容 |
| `networkidle`      | ⚡⚡ 中等   | 最完整 | 动态加载、SPA      |
| `load`             | ⚡ 最慢     | 最完整 | 需要所有资源       |

---

### `wait_for()` - 元素等待

#### 作用

等待元素满足特定条件。

#### 语法

```python
# 等待元素可见
element.wait_for(state="visible", timeout=30000)

# 等待元素隐藏
element.wait_for(state="hidden", timeout=30000)

# 等待元素附加到 DOM
element.wait_for(state="attached", timeout=30000)

# 等待元素从 DOM 中分离
element.wait_for(state="detached", timeout=30000)

# 等待元素稳定（位置和大小不变）
element.wait_for(state="stable", timeout=30000)
```

#### 常用状态

##### 1. `"visible"` - 元素可见

```python
button = page.locator("button#submit")
button.wait_for(state="visible", timeout=5000)
button.click()
```

##### 2. `"hidden"` - 元素隐藏

```python
loading = page.locator("#loading")
loading.wait_for(state="hidden", timeout=10000)
print("加载完成")
```

##### 3. `"attached"` - 元素附加到 DOM

```python
element = page.locator("#dynamic-content")
element.wait_for(state="attached", timeout=5000)
```

##### 4. `"detached"` - 元素从 DOM 中分离

```python
old_element = page.locator("#old-element")
old_element.wait_for(state="detached", timeout=5000)
print("元素已移除")
```

##### 5. `"stable"` - 元素稳定

```python
element = page.locator(".animate")
element.wait_for(state="stable", timeout=5000)
print("动画停止")
```

#### 完整示例

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()

    page.goto("https://example.com")

    # 等待按钮可见
    button = page.locator("button.submit")
    button.wait_for(state="visible", timeout=10000)
    button.click()

    # 等待加载完成
    loading = page.locator("#loading")
    loading.wait_for(state="hidden", timeout=10000)

    # 等待内容显示
    content = page.locator("#content")
    content.wait_for(state="visible", timeout=5000)

    browser.close()
```

#### 状态对比

| 状态       | 含义               | 使用场景                   |
| ---------- | ------------------ | -------------------------- |
| `visible`  | 元素可见且可交互   | 等待元素出现并准备操作     |
| `hidden`   | 元素不可见         | 等待元素消失（如加载完成） |
| `attached` | 元素在 DOM 中      | 等待动态内容插入           |
| `detached` | 元素不在 DOM 中    | 等待元素被移除             |
| `stable`   | 元素位置和大小稳定 | 等待动画或过渡完成         |

---

## 🎯 定位器 Locator

### 定位器基础

#### 作用

定位器用于查找页面元素，支持多种选择器。

#### 创建定位器

```python
# 使用 CSS 选择器
element = page.locator("button#submit")

# 使用文本内容
element = page.locator("text=点击我")

# 使用 XPath
element = page.locator("xpath=//button[@id='submit']")
```

#### 定位器特性

- **自动等待**：定位器会自动等待元素可见
- **重试机制**：操作前自动重试
- **链式调用**：支持链式操作

---

### 定位器方法

#### 1. 元素操作

##### 点击元素

```python
# 单击
page.locator("button").click()

# 双击
page.locator("button").dblclick()

# 右键点击
page.locator("button").click(button="right")

# 按住点击
page.locator("button").click(force=True)
```

##### 填写表单

```python
# 输入文本
page.locator("input[name='username']").fill("admin")

# 清除并输入
page.locator("input").clear()
page.locator("input").type("text", delay=100)
```

##### 选择选项

```python
# 单选
page.locator("select").select_option("option1")

# 多选
page.locator("select").select_option(["option1", "option2"])

# 按值选择
page.locator("select").select_option(value="value1")
```

#### 2. 获取内容

##### 获取文本

```python
# 获取文本内容
text = page.locator(".title").text_content()
print(text)

# 获取内部文本
text = page.locator(".title").inner_text()

# 获取 HTML
html = page.locator(".content").inner_html()
```

##### 获取属性

```python
# 获取属性值
href = page.locator("a.link").get_attribute("href")
id = page.locator("button").get_attribute("id")

# 获取所有属性
attributes = page.locator("img").evaluate("el => el.attributes")
```

#### 3. 检查状态

##### 检查元素是否存在

```python
# 检查元素是否可见
is_visible = page.locator(".element").is_visible()

# 检查元素是否存在
is_present = page.locator(".element").count() > 0

# 检查元素是否被选中
is_checked = page.locator("input[type='checkbox']").is_checked()

# 检查元素是否启用
is_enabled = page.locator("button").is_enabled()
```

#### 4. 获取多个元素

##### 获取所有匹配的元素

```python
# 获取所有元素
elements = page.locator("li.item").all()
for element in elements:
    print(element.text_content())

# 获取元素数量
count = page.locator(".item").count()

# 获取第一个元素
first = page.locator(".item").first

# 获取最后一个元素
last = page.locator(".item").last

# 获取第 n 个元素
nth = page.locator(".item").nth(2)  # 第3个元素（从0开始）
```

#### 5. 过滤元素

##### 按条件过滤

```python
# 按文本过滤
visible = page.locator("button").filter(has_text="提交")

# 按子元素过滤
with_sub = page.locator("div").filter(has=page.locator("span"))

# 可见的元素
visible = page.locator("button").filter(has_not_text="隐藏")

# 复合过滤
special = page.locator("li").filter(
    has_text="特殊",
    has=page.locator(".badge")
)
```

#### 6. 等待元素

##### 等待元素出现

```python
# 等待元素可见
page.locator(".loading").wait_for(state="hidden")

# 等待元素添加
element = page.locator("#dynamic")
element.wait_for(state="visible", timeout=5000)
```

---

### 常用选择器

#### 1. CSS 选择器

```python
# ID 选择器
page.locator("#myId")

# 类选择器
page.locator(".myClass")

# 标签选择器
page.locator("button")

# 属性选择器
page.locator("[name='username']")
page.locator("input[type='text']")

# 后代选择器
page.locator("div > span")
page.locator("div span")

# 相邻兄弟选择器
page.locator("h1 + p")

# 伪类选择器
page.locator("button:disabled")
page.locator("input:focus")
```

#### 2. 文本选择器

```python
# 精确匹配
page.locator("text=登录")

# 包含文本
page.locator("text=/登录|注册/")

# 不区分大小写
page.locator("text=/login/i")
```

#### 3. XPath 选择器

```python
# 使用 xpath 前缀
page.locator("xpath=//button[@id='submit']")

# 复杂 XPath
page.locator("xpath=//div[@class='container']//button[text()='提交']")
```

#### 4. 组合选择器

```python
# 第一个子元素
page.locator("div > span:first-child")

# 最后一个子元素
page.locator("li:last-child")

# nth-child
page.locator("li:nth-child(3)")
```

---

## 💡 最佳实践

### 1. 等待策略

#### 推荐等待方式

```python
# ✅ 推荐：明确等待元素可见
element = page.locator("button.submit")
element.wait_for(state="visible", timeout=10000)
element.click()

# ✅ 推荐：等待页面网络空闲
page.goto("https://example.com")
page.wait_for_load_state("networkidle")

# ❌ 不推荐：硬编码等待
import time
time.sleep(5)  # 不要使用固定等待
```

#### 等待优先级

```
1. 等待元素可见 (wait_for state="visible") - 最精确
2. 等待页面状态 (wait_for_load_state) - 适用于页面导航
3. 固定等待 (time.sleep) - 最后选择
```

### 2. 定位器使用

#### 推荐的定位方式

```python
# ✅ 推荐：使用稳定的选择器
page.locator("button#submit")

# ✅ 推荐：使用 data-testid
page.locator("[data-testid='submit-button']")

# ❌ 不推荐：使用脆弱的 XPath
page.locator("xpath=/html/body/div[1]/button[2]")
```

#### 选择器优先级

```
1. data-testid - 最稳定
2. ID 选择器 - 稳定
3. CSS 类名 - 可用
4. 文本匹配 - 可用于特定场景
5. XPath - 最后选择
```

### 3. 错误处理

#### 等待超时处理

```python
from playwright.sync_api import TimeoutError

try:
    element = page.locator("button")
    element.wait_for(state="visible", timeout=5000)
    element.click()
except TimeoutError:
    print("元素未出现，执行备用方案")
    # 备用逻辑
```

---

## 🔧 常见问题

### Q1: 什么时候使用 `wait_for_load_state`？

**A:**

- `domcontentloaded`：需要快速加载时
- `networkidle`：页面有动态内容（**推荐**）
- `load`：需要所有资源加载完成

### Q2: `wait_for` 和 `wait_for_load_state` 的区别？

**A:**

- `wait_for_load_state`：等待整个页面的加载状态
- `wait_for`：等待特定元素的状态

### Q3: 如何选择合适的等待超时时间？

**A:**

```python
# 快速操作：5秒
element.wait_for(state="visible", timeout=5000)

# 网络请求：10秒
element.wait_for(state="visible", timeout=10000)

# 慢速页面：30秒
element.wait_for(state="visible", timeout=30000)
```

### Q4: 为什么有时找不到元素？

**A:** 常见原因：

1. 元素还未加载 - 使用 `wait_for` 等待
2. 选择器错误 - 检查元素实际结构
3. 页面框架加载 - 等待 `networkidle`
4. 动态内容 - 增加超时时间

### Q5: 如何调试定位器？

**A:**

```python
# 打印定位器信息
element = page.locator("button")
print(f"元素数量: {element.count()}")
print(f"是否可见: {element.is_visible()}")

# 截图调试
page.screenshot(path="debug.png")

# 使用 Playwright Inspector
# 设置环境变量：PWDEBUG=1
```

### Q6: `first` 和 `nth(0)` 的区别？

**A:**

- `first`：语义清晰，返回第一个元素
- `nth(0)`：手动指定索引
- 推荐使用 `first`，更直观

---

## 💻 完整示例

### 示例 1：等待表单加载

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()

    # 1. 访问页面
    page.goto("https://example.com/form")

    # 2. 等待页面加载完成
    page.wait_for_load_state("networkidle")

    # 3. 等待表单可见
    form = page.locator("form#signup")
    form.wait_for(state="visible", timeout=10000)

    # 4. 填写表单
    page.locator("input[name='name']").fill("张三")
    page.locator("input[name='email']").fill("zhang@example.com")

    # 5. 提交表单
    page.locator("button[type='submit']").click()

    # 6. 等待成功消息
    success = page.locator(".success-message")
    success.wait_for(state="visible", timeout=5000)

    print("表单提交成功")
    browser.close()
```

### 示例 2：动态内容加载

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()

    page.goto("https://example.com/dynamic")

    # 等待加载指示器消失
    loading = page.locator(".loading")
    loading.wait_for(state="hidden", timeout=30000)

    # 获取所有动态内容
    items = page.locator(".item").all()
    print(f"找到 {len(items)} 个项目")

    for item in items:
        # 等待元素稳定
        item.wait_for(state="stable")

        # 获取文本
        title = item.locator(".title").text_content()
        print(f"标题: {title}")

    browser.close()
```

### 示例 3：异步操作

```python
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()

        # 导航并等待
        await page.goto("https://example.com")
        await page.wait_for_load_state("networkidle")

        # 等待按钮出现
        button = page.locator("button.action")
        await button.wait_for(state="visible", timeout=10000)

        # 点击按钮
        await button.click()

        # 等待结果
        result = page.locator(".result")
        await result.wait_for(state="visible", timeout=5000)

        text = await result.text_content()
        print(f"结果: {text}")

        await browser.close()

asyncio.run(main())
```

### 示例 4：复杂的定位策略

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()

    page.goto("https://example.com/products")

    # 等待产品列表加载
    page.locator(".product-list").wait_for(state="visible")

    # 获取所有产品
    products = page.locator(".product").all()

    for product in products:
        # 产品标题
        title = product.locator(".title").text_content()

        # 价格
        price = product.locator(".price").text_content()

        # 是否可购买
        button = product.locator("button.buy")
        is_available = button.is_enabled()

        print(f"{title} - {price} - 可购买: {is_available}")

    browser.close()
```

---

## 📊 性能优化建议

### 1. 减少不必要的等待

```python
# ❌ 慢速：使用固定等待
time.sleep(5)

# ✅ 快速：等待实际条件
element.wait_for(state="visible", timeout=5000)
```

### 2. 优先使用 `domcontentloaded`

```python
# ✅ 快速：只等待 DOM
page.wait_for_load_state("domcontentloaded")

# ❌ 慢速：等待所有资源
page.wait_for_load_state("load")
```

### 3. 批量操作

```python
# ✅ 高效：批量获取
elements = page.locator(".item").all()
for element in elements:
    text = element.text_content()

# ❌ 低效：逐个查找
for i in range(10):
    text = page.locator(f".item:nth-child({i})").text_content()
```

---

## 📋 方法速查表

### wait_for_load_state()

| 状态                 | 说明         | 使用场景     |
| -------------------- | ------------ | ------------ |
| `"load"`             | 所有资源加载 | 需要完整页面 |
| `"domcontentloaded"` | DOM 加载     | 快速页面     |
| `"networkidle"`      | 网络空闲     | SPA 动态内容 |

### wait_for()

| 状态         | 说明     | 使用场景    |
| ------------ | -------- | ----------- |
| `"visible"`  | 元素可见 | 点击/操作前 |
| `"hidden"`   | 元素隐藏 | 等待消失    |
| `"attached"` | 元素附加 | 动态内容    |
| `"detached"` | 元素分离 | 等待移除    |
| `"stable"`   | 元素稳定 | 动画停止    |

### 定位器方法

| 方法             | 说明         |
| ---------------- | ------------ |
| `click()`        | 点击         |
| `fill()`         | 填写         |
| `text_content()` | 获取文本     |
| `count()`        | 获取数量     |
| `all()`          | 获取所有元素 |
| `first`          | 第一个元素   |
| `nth(n)`         | 第 n 个元素  |
| `filter()`       | 过滤元素     |
| `wait_for()`     | 等待元素     |

---

**最后更新**: 2024-12-26
