# Python 关键语法执行说明

## 📖 目录

- [函数参数 Parameters](#函数参数-parameters)
- [返回值 Return](#返回值-return)
- [pass 关键字](#pass-关键字)
- [if **name** == "**main**"](#if-__name__---__main__)
- [with 语句](#with-语句)
- [async/await 异步编程](#asyncawait-异步编程)
- [装饰器 Decorator](#装饰器-decorator)
- [生成器 Generator](#生成器-generator)
- [上下文管理器 Context Manager](#上下文管理器-context-manager)
- [总结](#总结)

---

## 📝 函数参数 Parameters

### 作用

函数参数用于接收外部传入的数据，让函数更灵活。

### 参数类型

#### 1. 位置参数（Positional Arguments）

```python
def greet(name, age):
    print(f"Hello, {name}! You are {age} years old.")

# 使用
greet("Alice", 25)  # 必须按顺序传递
greet(25, "Alice")  # ❌ 错误：顺序颠倒
```

#### 2. 默认参数（Default Arguments）

```python
def greet(name, age=18):
    print(f"Hello, {name}! You are {age} years old.")

# 使用
greet("Alice")  # age 使用默认值 18
greet("Bob", 20)  # age 覆盖为 20
```

#### 3. 关键字参数（Keyword Arguments）

```python
def greet(name, age, city):
    print(f"Hello, {name}! You are {age} years old, from {city}.")

# 使用关键字参数，可以不按顺序
greet(city="Beijing", name="Alice", age=25)
greet("Bob", city="Shanghai", age=20)
```

#### 4. 可变参数（Variable Arguments）

##### `*args` - 接收多个位置参数

```python
def sum_numbers(*args):
    total = 0
    for num in args:
        total += num
    return total

# 使用
result = sum_numbers(1, 2, 3, 4, 5)  # 15
```

##### `**kwargs` - 接收多个关键字参数

```python
def print_info(**kwargs):
    for key, value in kwargs.items():
        print(f"{key}: {value}")

# 使用
print_info(name="Alice", age=25, city="Beijing")
# 输出：
# name: Alice
# age: 25
# city: Beijing
```

#### 5. 完整示例

```python
def func(positional, default=10, *args, keyword="value", **kwargs):
    """
    positional: 位置参数（必须）
    default: 默认参数（可选）
    *args: 可变位置参数
    keyword: 关键字参数
    **kwargs: 可变关键字参数
    """
    print(f"positional: {positional}")
    print(f"default: {default}")
    print(f"args: {args}")
    print(f"keyword: {keyword}")
    print(f"kwargs: {kwargs}")

# 调用示例
func(1, 2, 3, 4, keyword="test", extra="data")
```

### 参数传递规则

```python
# ✅ 正确顺序
def func(pos, default=10, *args, keyword="value", **kwargs):
    pass

# ❌ 错误：顺序不对
def func(pos, *args, default=10):  # default 必须在 *args 之前
    pass
```

### 解包参数

```python
def add(a, b, c):
    return a + b + c

# 列表解包
numbers = [1, 2, 3]
result = add(*numbers)  # 等同于 add(1, 2, 3)

# 字典解包
params = {"a": 1, "b": 2, "c": 3}
result = add(**params)  # 等同于 add(a=1, b=2, c=3)
```

---

## 🔄 返回值 Return

### 作用

返回值用于将函数的结果传递给调用者。

### 基本用法

```python
def add(a, b):
    return a + b

result = add(1, 2)
print(result)  # 3
```

### 返回多个值

```python
# 返回元组
def get_name_age():
    return "Alice", 25

name, age = get_name_age()

# 等效写法
def get_name_age():
    return ("Alice", 25)
```

### 无返回值

```python
def print_hello():
    print("Hello")
    # 没有 return，默认返回 None

result = print_hello()  # Hello
print(result)  # None
```

### 提前返回

```python
def check_age(age):
    if age < 0:
        return False  # 提前返回
    if age > 120:
        return False  # 提前返回

    return True  # 正常情况
```

### 返回不同类型

```python
def get_data(return_type):
    if return_type == "str":
        return "Hello"
    elif return_type == "int":
        return 42
    elif return_type == "list":
        return [1, 2, 3]
    else:
        return None

result = get_data("str")  # "Hello"
```

### return vs print

```python
# ❌ 错误理解
def add(a, b):
    print(a + b)  # 只是打印，不会返回

result = add(1, 2)  # 输出: 3
print(result)  # None

# ✅ 正确
def add(a, b):
    return a + b  # 返回值

result = add(1, 2)  # 不会输出
print(result)  # 3
```

---

## 🔇 pass 关键字

### 作用

占位符，表示"什么都不做"，用于语法上需要代码但逻辑上不需要的地方。

### 使用场景

#### 1. 空函数定义

```python
def future_function():
    """将来要实现的功能"""
    pass  # 先占位

def future_function():
    """将来要实现的功能"""
    # 没有 pass 会报语法错误
    # SyntaxError: unexpected EOF while parsing
```

#### 2. 空类定义

```python
class Animal:
    pass  # 暂时不需要属性和方法

class Dog(Animal):
    pass  # 继承但暂时不添加新内容
```

#### 3. 空条件分支

```python
age = 25

if age < 18:
    pass  # 未满18岁，暂时不需要处理
elif age < 65:
    print("成年人")
else:
    print("老年人")
```

#### 4. 异常处理占位

```python
try:
    risky_operation()
except Exception:
    pass  # 暂时忽略错误
```

### pass vs 注释

```python
# ❌ 错误：注释不算代码
def func():
    # 将来实现

# ✅ 正确：使用 pass
def func():
    pass  # 将来实现
```

### pass vs 省略号 ...

```python
# pass 表示"什么都不做"
def func1():
    pass

# ... (省略号) 也可以用作占位符
def func2():
    ...

# 效果相同，但省略号通常在交互式环境中使用
```

### 实际示例

```python
# 项目中的占位函数
def process_data(data):
    """处理数据（待实现）"""
    pass  # 占位，避免语法错误

def main():
    data = get_data()
    process_data(data)  # 暂时什么都不做

if __name__ == "__main__":
    main()
```

---

## 🔍 `if __name__ == "__main__":`

### 作用

控制模块在被导入和直接执行时的不同行为。

### 原理

- **`__name__`** 是 Python 的内置变量，表示当前模块的名称
- 当**直接运行**脚本时：`__name__ == "__main__"`
- 当**被导入**时：`__name__ == "模块名"`

### 示例

#### 文件：`module.py`

```python
def func():
    print("这是一个函数")

if __name__ == "__main__":
    print("直接运行此模块")
    func()
else:
    print(f"被导入为模块: {__name__}")
```

#### 直接运行

```bash
python module.py
```

**输出：**

```
直接运行此模块
这是一个函数
```

#### 作为模块导入

```python
import module  # 或者 from module import func
```

**输出：**

```
被导入为模块: module
```

### 为什么要使用？

✅ **优点**：

1. 可复用：函数可以被其他模块导入使用
2. 可测试：模块可以被导入进行单元测试
3. 清晰分离：将模块的主要逻辑和入口代码分开

✅ **常见用途**：

```python
# 主程序入口
if __name__ == "__main__":
    print("程序开始...")
    main()
    print("程序结束")
```

### 项目中的使用

在 `chinadrugtrials/app.py` 中：

```python
if __name__ == "__main__":
    main()
```

**作用**：当直接运行此脚本时执行 `main()` 函数，但不会在被导入时执行。

---

## 🎯 `with` 语句

### 作用

自动管理资源的获取和释放，确保资源被正确关闭。

### 原理

`with` 语句使用**上下文管理器协议**：

- `__enter__()` - 进入时调用
- `__exit__()` - 退出时调用（即使是异常）

### 基本语法

```python
with 上下文管理器:
    代码块
    # 自动清理资源
```

### 常见用途

#### 1. 文件操作

```python
# ❌ 不推荐：手动管理
file = open("example.txt", "w")
file.write("Hello")
file.close()  # 可能忘记调用

# ✅ 推荐：自动管理
with open("example.txt", "w") as file:
    file.write("Hello")
    # 自动关闭文件，即使发生异常
```

#### 2. 多个资源

```python
# 同时打开多个文件
with open("file1.txt") as f1, open("file2.txt") as f2:
    data1 = f1.read()
    data2 = f2.read()
```

### Playwright 中的使用

在 `chinadrugtrials/app.py` 中：

```python
with sync_playwright() as playwright:
    browser, context = utils.create_browser_context(playwright)
    try:
        # 使用浏览器
        pass
    finally:
        context.close()
        browser.close()
    # 自动清理 playwright 资源
```

**作用**：确保 Playwright 资源被正确释放，即使在发生异常时。

### 对比：使用和不使用

| 方式          | 需要手动清理 | 异常时是否清理 |
| ------------- | ------------ | -------------- |
| 不使用 `with` | ✅ 是        | ❌ 否          |
| 使用 `with`   | ❌ 否        | ✅ 是          |

### 等价代码

```python
# 使用 with
with open("file.txt") as f:
    content = f.read()

# 等价于
f = open("file.txt")
try:
    content = f.read()
finally:
    f.close()
```

---

## ⚡ `async/await` 异步编程

### 作用

实现异步编程，提高 I/O 密集型任务的性能。

### 核心概念

- **`async`**：声明异步函数（协程函数）
- **`await`**：等待异步操作完成
- **协程**：可以暂停和恢复的函数

### 基本语法

#### 定义异步函数

```python
async def fetch_data():
    """异步函数（协程函数）"""
    await asyncio.sleep(1)
    return "数据"

# 普通函数 vs 异步函数
def normal_function():
    return "数据"  # 同步

async def async_function():
    return "数据"  # 异步
```

#### 调用异步函数

```python
# 必须在异步环境中调用
async def main():
    result = await fetch_data()
    print(result)

# 运行异步函数
asyncio.run(main())
```

### 关键区别

#### 1. 同步 vs 异步

```python
# 同步版本 - 串行执行
def sync_process():
    result1 = download_url("url1")  # 等待完成
    result2 = download_url("url2")  # 等待完成
    # 总耗时：2秒

# 异步版本 - 并发执行
async def async_process():
    result1, result2 = await asyncio.gather(
        download_url("url1"),
        download_url("url2")
    )
    # 总耗时：1秒
```

#### 2. `await` 的作用

```python
# ❌ 错误：忘记 await
async def wrong():
    result = fetch_data()  # 返回协程对象，不是数据
    print(result)  # <coroutine object...>

# ✅ 正确：使用 await
async def correct():
    result = await fetch_data()  # 等待并获取结果
    print(result)  # "数据"
```

### 并发处理

#### 使用 `asyncio.gather()`

```python
# 并发执行多个任务
results = await asyncio.gather(
    task1(),
    task2(),
    task3()
)
# 所有任务同时执行
```

#### 使用 `asyncio.create_task()`

```python
# 启动后台任务
task = asyncio.create_task(fetch_data())

# 继续执行其他操作
do_something_else()

# 等待任务完成
result = await task
```

### 在项目中的应用

#### 项目：`chinadrugtrials_v2/app.py`

```python
async def main():
    # 创建 Playwright 实例（异步）
    async with async_playwright() as playwright:
        await run(playwright)

# 运行异步程序
asyncio.run(main())
```

**关键点**：

1. **`async with`** - 异步上下文管理器
2. **`await`** - 等待异步操作完成
3. **`asyncio.run()`** - 运行异步主函数

#### 异步函数调用流程

```python
async def process_page_range(playwright, start_page, end_page, task_id):
    """异步处理页面范围"""

    # 创建浏览器（异步）
    browser, context = await create_browser_context(playwright)

    try:
        page = await init_browser(context)

        # 等待页面加载（异步）
        await page.goto(url, wait_until="networkidle")

        # 异步操作
        content = await page.content()

    finally:
        # 异步清理
        await context.close()
        await browser.close()
```

### 常见错误

#### 错误 1：忘记 await

```python
async def fetch():
    await asyncio.sleep(1)

async def main():
    fetch()  # ❌ 错误：协程对象未执行
    await fetch()  # ✅ 正确
```

#### 错误 2：在同步函数中调用异步函数

```python
def sync_function():
    result = await async_function()  # ❌ 错误
    # 'await' outside async function

# ✅ 正确
async def async_wrapper():
    result = await async_function()
```

### 性能对比

```python
import asyncio
import time

# 同步版本
def sync_download():
    start = time.time()
    for i in range(5):
        time.sleep(1)  # 模拟网络请求
    print(f"同步耗时: {time.time() - start:.2f}秒")
    # 输出：同步耗时: 5.00秒

# 异步版本
async def async_download():
    start = time.time()
    await asyncio.gather(*[asyncio.sleep(1) for _ in range(5)])
    print(f"异步耗时: {time.time() - start:.2f}秒")
    # 输出：异步耗时: 1.00秒

asyncio.run(async_download())
```

---

## 🎨 装饰器 Decorator

### 作用

在不修改原函数的情况下，给函数添加额外功能。

### 基本语法

```python
def decorator(func):
    def wrapper(*args, **kwargs):
        # 装饰逻辑
        result = func(*args, **kwargs)
        # 装饰逻辑
        return result
    return wrapper

@decorator
def function():
    pass
```

### 简单示例

```python
def log_execution(func):
    def wrapper(*args, **kwargs):
        print(f"执行函数: {func.__name__}")
        result = func(*args, **kwargs)
        print(f"函数完成")
        return result
    return wrapper

@log_execution
def add(a, b):
    return a + b

# 调用
result = add(1, 2)
# 输出：
# 执行函数: add
# 函数完成
```

### 常见装饰器

#### 1. `@staticmethod` 和 `@classmethod`

```python
class Calculator:
    @staticmethod
    def add(a, b):
        # 不需要 self 参数
        return a + b

    @classmethod
    def create(cls):
        # 第一个参数是类本身
        return cls()
```

#### 2. `@property`

```python
class Circle:
    def __init__(self, radius):
        self._radius = radius

    @property
    def area(self):
        # 作为属性访问
        return 3.14 * self._radius ** 2

circle = Circle(5)
print(circle.area)  # 78.5（不用调用方法）
```

### 装饰器链

```python
def bold(func):
    def wrapper(*args, **kwargs):
        return f"<b>{func(*args, **kwargs)}</b>"
    return wrapper

def italic(func):
    def wrapper(*args, **kwargs):
        return f"<i>{func(*args, **kwargs)}</i>"
    return wrapper

@bold
@italic
def greet(name):
    return f"Hello, {name}"

print(greet("Alice"))
# 输出：<b><i>Hello, Alice</i></b>
```

---

## 🔄 生成器 Generator

### 作用

按需生成数据，节省内存。

### 基本语法

```python
# 使用 yield 关键字
def generator():
    yield 1
    yield 2
    yield 3

# 使用生成器
gen = generator()
print(next(gen))  # 1
print(next(gen))  # 2
print(next(gen))  # 3
```

### 对比：列表 vs 生成器

```python
# 列表：一次性生成所有数据
def make_list(n):
    return [x ** 2 for x in range(n)]

numbers = make_list(1000000)  # 占用大量内存

# 生成器：按需生成
def make_generator(n):
    for x in range(n):
        yield x ** 2

numbers = make_generator(1000000)  # 内存友好
```

### 生成器表达式

```python
# 列表推导式
squares = [x ** 2 for x in range(10)]

# 生成器表达式
squares = (x ** 2 for x in range(10))
```

### 实际应用

```python
# 读取大文件
def read_large_file(filename):
    with open(filename) as f:
        for line in f:
            yield line.strip()

# 使用生成器逐行处理
for line in read_large_file("huge_file.txt"):
    process(line)  # 不占用大量内存
```

---

## 🎯 上下文管理器 Context Manager

### 作用

控制进入和退出某个上下文时的行为。

### 实现方式

#### 1. 使用类

```python
class Timer:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        self.start = time.time()
        print(f"开始 {self.name}")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        elapsed = time.time() - self.start
        print(f"{self.name} 耗时: {elapsed:.2f}秒")

# 使用
with Timer("处理数据"):
    process_data()
```

#### 2. 使用装饰器

```python
from contextlib import contextmanager

@contextmanager
def timer(name):
    start = time.time()
    print(f"开始 {name}")
    try:
        yield
    finally:
        elapsed = time.time() - start
        print(f"{name} 耗时: {elapsed:.2f}秒")

# 使用
with timer("处理数据"):
    process_data()
```

### `contextmanager` 的使用

```python
from contextlib import contextmanager

@contextmanager
def change_dir(path):
    old_dir = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old_dir)

# 使用
with change_dir("/tmp"):
    print(os.getcwd())  # /tmp
print(os.getcwd())  # 原目录
```

---

## 📚 总结

### 语法对比表

| 语法                        | 作用         | 示例                                |
| --------------------------- | ------------ | ----------------------------------- |
| `def func(param=value)`     | 函数参数定义 | `def add(a, b=0): return a + b`     |
| `return`                    | 返回值       | `return result`                     |
| `pass`                      | 占位符       | `def func(): pass`                  |
| `if __name__ == "__main__"` | 模块入口控制 | `if __name__ == "__main__": main()` |
| `with`                      | 资源管理     | `with open("file") as f: ...`       |
| `async def`                 | 定义异步函数 | `async def fetch(): ...`            |
| `await`                     | 等待异步操作 | `await async_function()`            |
| `@decorator`                | 函数装饰     | `@log def func(): ...`              |
| `yield`                     | 生成器       | `def gen(): yield x`                |

### 使用场景建议

#### 函数参数

✅ **使用位置参数**：必须传入、顺序重要

```python
def connect(host, port):
    pass

connect("localhost", 8080)
```

✅ **使用默认参数**：可选参数

```python
def greet(name, prefix="Hello"):
    return f"{prefix}, {name}!"

greet("Alice")  # 使用默认值
```

✅ **使用关键字参数**：可读性强

```python
def create_user(name, age, city):
    pass

create_user(name="Alice", age=25, city="Beijing")
```

✅ **使用可变参数**：不确定参数数量

```python
def sum_all(*args):
    return sum(args)

result = sum_all(1, 2, 3, 4, 5)
```

#### 返回值

✅ **使用 return**：需要传递结果

```python
def calculate(a, b):
    return a + b  # 返回结果
```

✅ **不需要 return**：只执行操作

```python
def print_info():
    print("Info")  # 不需要返回
```

#### pass 关键字

✅ **使用 pass**：占位符

```python
def future_function():
    pass  # 待实现
```

#### `if __name__ == "__main__"`

✅ **使用**：

- 主程序入口
- 模块可以有独立功能
- 需要被其他模块导入

```python
def helper():
    pass

if __name__ == "__main__":
    main()
```

#### `with` 语句

✅ **使用**：

- 文件操作
- 数据库连接
- 网络请求
- 任何需要清理的资源

```python
with open("file.txt") as f:
    content = f.read()
```

#### `async/await`

✅ **使用**：

- I/O 密集型任务
- 网络请求
- 并发处理
- 提高性能

```python
async def main():
    results = await asyncio.gather(task1(), task2())

asyncio.run(main())
```

### 项目中的实际应用

#### 同步项目：`chinadrugtrials/app.py`

```python
def process_pages_range(start_page, end_page, thread_id):
    with sync_playwright() as playwright:
        browser, context = utils.create_browser_context(playwright)
        try:
            # 处理逻辑
            pass
        finally:
            context.close()
            browser.close()

if __name__ == "__main__":
    main()
```

**特点**：

- 使用 `with` 管理 Playwright 资源
- 使用 `if __name__ == "__main__"` 作为入口
- 多线程同步处理

#### 异步项目：`chinadrugtrials_v2/app.py`

```python
async def process_page_range(playwright, start_page, end_page, task_id):
    browser, context = await create_browser_context(playwright)
    try:
        # 异步处理
        await page.goto(url)
    finally:
        await context.close()
        await browser.close()

async def main():
    async with async_playwright() as playwright:
        await run(playwright)

if __name__ == "__main__":
    asyncio.run(main())
```

**特点**：

- 使用 `async with` 管理资源
- 使用 `await` 等待异步操作
- 使用 `asyncio.run()` 运行
- 并发性能更好

---

## 💡 最佳实践

### 1. 资源管理

```python
# ✅ 推荐
with open("file.txt") as f:
    data = f.read()

# ❌ 不推荐
f = open("file.txt")
data = f.read()
f.close()  # 可能忘记
```

### 2. 异步函数

```python
# ✅ 正确
async def fetch():
    await asyncio.sleep(1)

# ❌ 错误
def sync():
    await asyncio.sleep(1)  # await 不能在同步函数中
```

### 3. 模块入口

```python
# ✅ 推荐
def main():
    pass

if __name__ == "__main__":
    main()

# ❌ 不推荐
def main():
    pass

main()  # 导入时也会执行
```

---

**最后更新**: 2024-12-26
