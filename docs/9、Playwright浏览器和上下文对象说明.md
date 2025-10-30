# Playwright 浏览器和上下文对象说明

## 📖 目录

- [概述](#概述)
- [Browser 对象](#browser-对象)
- [BrowserContext 对象](#browsercontext-对象)
- [窗口模式设置](#窗口模式设置)
- [Cookie 管理](#cookie-管理)
- [请求头 Headers 管理](#请求头-headers-管理)
- [使用场景建议](#使用场景建议)
- [完整示例](#完整示例)
- [常见问题](#常见问题)

---

## 📌 概述

Playwright 中有两个核心对象用于管理浏览器：

### 关系图

```
Playwright
    ↓
Browser (浏览器实例)
    ↓
BrowserContext (浏览器上下文)
    ↓
Page (页面/标签页)
```

### 概念对比

| 对象               | 作用         | 类比             |
| ------------------ | ------------ | ---------------- |
| **Browser**        | 浏览器进程   | 整个浏览器程序   |
| **BrowserContext** | 浏览器上下文 | 独立的浏览器会话 |
| **Page**           | 页面         | 单个标签页       |

### 核心要点

- **一个 Browser** 可以有**多个 BrowserContext**
- **一个 BrowserContext** 可以有**多个 Page**
- 不同 **BrowserContext** 之间**隔离**（Cookie、本地存储等不共享）

---

## 🌐 Browser 对象

### 作用

管理浏览器进程的启动和关闭。

### 创建方式

#### 同步 API

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch()  # 或 firefox, webkit
    # 使用浏览器
    browser.close()
```

#### 异步 API

```python
from playwright.async_api import async_playwright

async with async_playwright() as p:
    browser = await p.chromium.launch()
    # 使用浏览器
    await browser.close()
```

### 主要方法

#### 1. `browser.launch()`

启动浏览器。

```python
browser = playwright.chromium.launch(
    headless=False,           # 是否无窗口模式
    slow_mo=500,              # 操作延迟（毫秒）
    args=[                    # 浏览器启动参数
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox"
    ]
)
```

#### 2. `browser.new_context()`

创建新的浏览器上下文。

```python
context = await browser.new_context(
    viewport={"width": 1920, "height": 1080},
    user_agent="Mozilla/5.0...",
    locale="zh-CN"
)
```

#### 3. `browser.contexts`

获取所有上下文。

```python
all_contexts = browser.contexts
print(f"当前有 {len(all_contexts)} 个上下文")
```

#### 4. `browser.close()`

关闭浏览器。

```python
await browser.close()
```

### 常用参数

```python
browser = playwright.chromium.launch(
    # 窗口模式
    headless=False,           # False=有窗口, True=无窗口

    # 性能设置
    slow_mo=500,              # 操作延迟（毫秒）

    # 浏览器参数
    args=[
        "--disable-blink-features=AutomationControlled",  # 隐藏自动化标识
        "--disable-dev-shm-usage",
        "--no-sandbox",
        "--disable-setuid-sandbox",
        "--disable-web-security",      # 禁用同源策略
        "--disable-features=IsolateOrigins,site-per-process"
    ],

    # 调试设置
    devtools=False,           # 是否打开开发者工具
    channel=None              # 使用特定渠道（如 "chrome"）
)
```

---

## 🎯 BrowserContext 对象

### 作用

管理浏览器的独立会话，包括 Cookie、本地存储、权限等。

### 创建方式

```python
# 从 Browser 创建
context = await browser.new_context()

# 直接创建（API 会自动管理 Browser）
context = await playwright.chromium.launch_persistent_context(
    user_data_dir="./user_data"
)
```

### 主要方法

#### 1. 页面管理

```python
# 创建新页面
page = await context.new_page()

# 获取所有页面
pages = context.pages
print(f"当前有 {len(pages)} 个页面")

# 获取第一个页面
first_page = pages[0]

# 等待新页面
async with context.expect_page() as page_info:
    await button.click()
new_page = await page_info.value
```

#### 2. Cookie 管理

```python
# 添加 Cookie
await context.add_cookies([
    {
        "name": "session_id",
        "value": "abc123",
        "domain": ".example.com",
        "path": "/"
    }
])

# 获取所有 Cookie
cookies = await context.cookies()
for cookie in cookies:
    print(f"{cookie['name']}: {cookie['value']}")

# 获取指定 URL 的 Cookie
cookies = await context.cookies("https://example.com")

# 清除所有 Cookie
await context.clear_cookies()
```

#### 3. 请求头管理

```python
# 设置额外的请求头
await context.set_extra_http_headers({
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1"
})

# 这些请求头会在所有页面的请求中使用
```

#### 4. 权限管理

```python
# 授予权限
context = await browser.new_context(
    permissions=["geolocation", "notifications"]
)

# 或在运行时授予
await context.grant_permissions(["camera"])
```

#### 5. 路由拦截

```python
# 拦截请求
await context.route("**/*.png", lambda route: route.abort())
await context.route("**/api/**", lambda route: route.continue_())
```

### 常用参数

```python
context = await browser.new_context(
    # 视口设置
    viewport={"width": 1920, "height": 1080},

    # 用户代理
    user_agent="Mozilla/5.0...",

    # 语言和时区
    locale="zh-CN",
    timezone_id="Asia/Shanghai",

    # 权限
    permissions=["geolocation", "camera", "microphone"],

    # 地理信息
    geolocation={"latitude": 39.9042, "longitude": 116.4074},

    # 颜色方案
    color_scheme="dark",  # light, dark, no-preference

    # 是否启用 JavaScript
    java_script_enabled=True,

    # 是否允许下载
    accept_downloads=True,

    # 忽略 HTTPS 错误
    ignore_https_errors=True,

    # 最大并发页面数
    max_pages_per_context=5
)
```

---

## 🪟 窗口模式设置

### 有窗口模式 (GUI)

```python
# 显示浏览器窗口
browser = await playwright.chromium.launch(
    headless=False,  # 有窗口
    slow_mo=500      # 减慢操作速度，便于观察
)
```

**适用场景**：

- 调试和开发
- 需要人工交互
- 需要查看操作过程

### 无窗口模式 (Headless)

```python
# 不显示浏览器窗口
browser = await playwright.chromium.launch(
    headless=True  # 无窗口
)
```

**适用场景**：

- 生产环境
- 自动化测试
- 服务器端运行
- 提高性能

### 两种模式对比

| 特性     | 有窗口   | 无窗口   |
| -------- | -------- | -------- |
| 性能     | 较慢     | 较快     |
| CPU/内存 | 较高     | 较低     |
| 是否可见 | 可见     | 不可见   |
| 适用环境 | 开发调试 | 生产环境 |
| 用户体验 | 可观察   | 后台运行 |

---

## 🍪 Cookie 管理

### 设置 Cookie

#### 方法 1：在创建 Context 时设置

```python
context = await browser.new_context()

await context.add_cookies([
    {
        "name": "session_id",
        "value": "abc123",
        "domain": ".example.com",
        "path": "/",
        "expires": 1735689600,  # 时间戳
        "httpOnly": True,
        "secure": True,
        "sameSite": "Lax"
    }
])
```

#### 方法 2：在 Page 中设置

```python
# 在访问页面后设置
await page.goto("https://example.com")
await context.add_cookies([...])
```

### 获取 Cookie

```python
# 获取所有 Cookie
cookies = await context.cookies()

# 获取指定域名的 Cookie
cookies = await context.cookies("https://example.com")

# 打印 Cookie
for cookie in cookies:
    print(f"{cookie['name']}: {cookie['value']}")
```

### 清除 Cookie

```python
# 清除所有 Cookie
await context.clear_cookies()

# 只清除特定域名的 Cookie（通过设置域名为 "" 后重新添加）
```

### Cookie 参数说明

```python
{
    "name": "session_id",      # Cookie 名称（必需）
    "value": "abc123",         # Cookie 值（必需）
    "domain": ".example.com",  # 域名（必需）
    "path": "/",               # 路径（必需）
    "expires": 1735689600,     # 过期时间（时间戳）
    "httpOnly": True,          # 是否仅 HTTP 访问
    "secure": True,            # 是否仅在 HTTPS 下发送
    "sameSite": "Lax"          # SameSite 属性：Strict, Lax, None
}
```

### 实际示例

```python
async def set_login_cookies(context):
    """设置登录 Cookie"""
    await context.add_cookies([
        {
            "name": "auth_token",
            "value": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
            "domain": ".mydomain.com",
            "path": "/",
            "httpOnly": True,
            "secure": True
        },
        {
            "name": "user_id",
            "value": "12345",
            "domain": ".mydomain.com",
            "path": "/"
        }
    ])
```

---

## 📋 请求头 Headers 管理

### 在 Context 级别设置

```python
# 设置全局请求头（所有页面共享）
context = await browser.new_context()

await context.set_extra_http_headers({
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none"
})
```

### 在 Page 级别设置

```python
page = await context.new_page()

await page.set_extra_http_headers({
    "Custom-Header": "value"
})
```

### 常用请求头示例

#### 1. 模拟真实浏览器

```python
headers = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none"
}
```

#### 2. 模拟 API 请求

```python
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer token123",
    "X-API-Key": "your-api-key"
}
```

#### 3. 自定义请求

```python
headers = {
    "Referer": "https://example.com",
    "Origin": "https://example.com",
    "X-Requested-With": "XMLHttpRequest"
}
```

---

## 🎯 使用场景建议

### 场景 1：多账户登录

**需求**：同时登录多个账户

```python
async def create_contexts_for_accounts(browser, accounts):
    """为每个账户创建独立的上下文"""
    contexts = []
    for account in accounts:
        context = await browser.new_context()

        # 设置该账户的 Cookie
        await context.add_cookies([
            {
                "name": "session",
                "value": account["session_token"],
                "domain": ".example.com",
                "path": "/"
            }
        ])
        contexts.append(context)

    return contexts
```

### 场景 2：跨站点测试

**需求**：在同一浏览器中测试不同站点

```python
# 上下文隔离，避免 Cookie 混乱
context1 = await browser.new_context()  # 站点 A
context2 = await browser.new_context()  # 站点 B

page1 = await context1.new_page()
page2 = await context2.new_page()

await page1.goto("https://site-a.com")
await page2.goto("https://site-b.com")
```

### 场景 3：模拟不同设备

**需求**：在同一会话中切换不同设备

```python
# 桌面端上下文
desktop_context = await browser.new_context(
    viewport={"width": 1920, "height": 1080},
    user_agent="Mozilla/5.0...Desktop..."
)

# 移动端上下文
mobile_context = await browser.new_context(
    viewport={"width": 375, "height": 667},
    user_agent="Mozilla/5.0...Mobile..."
)
```

### 场景 4：批量爬虫

**需求**：使用不同 Context 避免被封

```python
for i in range(10):
    context = await browser.new_context(
        user_agent=f"User-Agent-{i}"
    )

    page = await context.new_page()
    await page.goto(url)

    # 处理完成后清理
    await context.close()
```

---

## 💻 完整示例

### 示例 1：基础使用

```python
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        # 启动浏览器（有窗口）
        browser = await p.chromium.launch(headless=False)

        # 创建上下文
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0...",
            locale="zh-CN",
            permissions=["geolocation"]
        )

        # 设置请求头
        await context.set_extra_http_headers({
            "Accept-Language": "zh-CN,zh;q=0.9"
        })

        # 设置 Cookie
        await context.add_cookies([
            {
                "name": "session",
                "value": "abc123",
                "domain": ".example.com",
                "path": "/"
            }
        ])

        # 创建页面
        page = await context.new_page()
        await page.goto("https://example.com")

        # 清理
        await context.close()
        await browser.close()

asyncio.run(main())
```

### 示例 2：多上下文管理

```python
async def manage_multiple_contexts():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        # 上下文列表
        contexts = []

        # 创建多个上下文
        for i in range(3):
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080}
            )
            contexts.append(context)

            # 为每个上下文添加不同的 Cookie
            await context.add_cookies([
                {
                    "name": "user_id",
                    "value": str(i),
                    "domain": ".example.com",
                    "path": "/"
                }
            ])

        # 使用上下文
        for i, context in enumerate(contexts):
            page = await context.new_page()
            await page.goto(f"https://example.com/user/{i}")
            print(f"访问用户 {i}")

        # 清理
        for context in contexts:
            await context.close()

        await browser.close()
```

### 示例 3：高级配置

```python
async def advanced_configuration():
    async with async_playwright() as p:
        # 启动浏览器
        browser = await p.chromium.launch(
            headless=False,
            slow_mo=500,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox"
            ]
        )

        # 创建上下文（完整配置）
        context = await browser.new_context(
            # 视口
            viewport={"width": 1920, "height": 1080},

            # 用户代理
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",

            # 语言和时区
            locale="zh-CN",
            timezoneCA_id="Asia/Shanghai",

            # 权限
            permissions=["geolocation", "camera", "microphone"],

            # 地理位置
            geolocation={"latitude": 39.9042, "longitude": 116.4074},

            # 颜色方案
            color_scheme="light",

            # 功能开关
            java_script_enabled=True,
            accept_downloads=True,
            ignore_https_errors=False,

            # 最大页面数
            max_pages_per_context=5
        )

        # 设置请求头
        await context.set_extra_http_headers({
            "Accept": "text/html,delapplication/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive"
        })

        # 设置 Cookie
        await context.add_cookies([
            {
                "name": "session_id",
                "value": "abc123",
                "domain": ".example.com",
                "path": "/",
                "httpOnly": True,
                "secure": True,
                "sameSite": "Lax"
            }
        ])

        # 添加初始脚本
        await context.add_init_script("""
            // 修改 navigator.webdriver
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """)

        # 使用上下文
        page = await context.new_page()
        await page.goto("https://example.com")

        # 清理
        await context.close()
        await browser.close()
```

---

## 📊 Cookie 和 Headers 优先级

### 优先级顺序

```
页面级别的请求头 > Context 级别的请求头 > 默认请求头
```

### 示例

```python
# Context 级别（全局）
await context.set_extra_http_headers({"Custom": "context"})

# Page 级别（覆盖）
page = await context.new_page()
await page.set_extra_http_headers({"Custom": "page"})

# 实际请求将使用 Page 级别的值
```

---

## 🔧 常见问题

### Q1: Browser vs BrowserContext 的区别？

**A:**

- **Browser**：浏览器进程本身，管理所有上下文
- **BrowserContext**：独立的会话，包含 Cookie、存储、权限等

### Q2: 什么时候需要多个 BrowserContext？

**A:**

- 多账户登录（隔离 Cookie）
- 跨站点测试（避免干扰）
- 模拟不同设备/环境
- 批量处理（避免被封）

### Q3: headless 和 non-headless 性能差异？

**A:**

- **headless**：约快 10-30%，资源占用少
- **non-headless**：便于调试，但性能稍低

### Q4: 如何持久化 Cookie？

**A:**
使用 `launch_persistent_context`：

```python
context = await playwright.chromium.launch_persistent_context(
    user_data_dir="./user_data",
    headless=False
)

# Cookie 会自动保存到 user_data 目录
```

### Q5: 如何清除所有数据和设置？

**A:**

```python
# 清除 Cookie
await context.clear_cookies()

# 清除存储（localStorage, sessionStorage）
await page.evaluate("localStorage.clear()")
await page.evaluate("sessionStorage.clear()")
```

### Q6: Context 之间的数据是否共享？

**A:**
**不共享**。每个 Context 是独立的：

- Cookie 不共享
- localStorage 不共享
- sessionStorage 不共享
- 但共享 Browser 进程

---

## 📋 参数速查表

### Browser.launch() 参数

| 参数       | 类型 | 默认值  | 说明             |
| ---------- | ---- | ------- | ---------------- |
| `headless` | bool | `True`  | 无窗口模式       |
| `slow_mo`  | int  | `0`     | 操作延迟（毫秒） |
| `args`     | list | `[]`    | 浏览器启动参数   |
| `devtools` | bool | `False` | 打开开发者工具   |

### BrowserContext.new_context() 参数

| 参数                  | 类型 | 说明                                       |
| --------------------- | ---- | ------------------------------------------ |
| `viewport`            | dict | 视口大小 `{"width": 1920, "height": 1080}` |
| `user_agent`          | str  | 用户代理字符串                             |
| `locale`              | str  | 语言代码                                   |
| `timezone_id`         | str  | 时区                                       |
| `permissions`         | list | 权限列表                                   |
| `java_script_enabled` | bool | 是否启用 JS                                |
| `accept_downloads`    | bool | 是否允许下载                               |

---

## 💡 最佳实践

### 1. 资源管理

```python
# ✅ 推荐：使用 with/asyncio
async with async_playwright() as p:
    browser = await p.chromium.launch()
    context = await browser.new_context()
    # 自动清理
```

### 2. 上下文隔离

```python
# ✅ 推荐：每个任务使用独立上下文
for task in tasks:
    context = await browser.new_context()
    try:
        # 处理任务
        pass
    finally:
        await context.close()
```

### 3. 性能优化

```python
# ✅ 推荐：在 headless 模式下运行
browser = await playwright.chromium.launch(headless=True)
```

### 4. Cookie 管理

```python
# ✅ 推荐：在访问页面后设置 Cookie
page = await context.new_page()
await page.goto("https://example.com")
await context.add_cookies([...])  # 设置 Cookie
await page.goto("https://example.com/profile")  # 使用 Cookie
```

---

**最后更新**: 2024-12-26
