# Playwright XPath 元素查找指南

## 📍 XPath 基础

Playwright 支持多种元素定位方式，XPath 是其中之一。

---

## 🎯 XPath 在 Playwright 中的用法

### 基本语法

```python
# 使用 xpath: 前缀
page.locator("xpath=//div")

# 或者直接使用 // 开头的表达式
page.locator("//div")
```

---

## 📝 常用 XPath 表达式

### 1. 基本定位

```python
# 查找所有 div 元素
divs = page.locator("xpath=//div")

# 查找所有链接
links = page.locator("xpath=//a")

# 查找所有按钮
buttons = page.locator("xpath=//button")
```

### 2. 按属性查找

```python
# 按 class 查找
menu = page.locator("xpath=//div[@class='menu']")

# 按 id 查找
header = page.locator("xpath=//div[@id='header']")

# 按属性查找
custom = page.locator("xpath=//input[@type='text']")
```

### 3. 按文本内容查找

```python
# 精确匹配文本
login_btn = page.locator("xpath=//button[text()='登录']")

# 包含特定文本
links = page.locator("xpath=//a[contains(text(), '试验')]")

# 不区分大小写
items = page.locator("xpath=//div[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'test')]")
```

### 4. 层级关系

```python
# 子元素
child = page.locator("xpath=//div[@class='parent']//a")

# 直接子元素
direct_child = page.locator("xpath=//div[@class='parent']/a")

# 父元素
parent = page.locator("xpath=//a[text()='链接']/..")

# 兄弟元素
sibling = page.locator("xpath=//h1/following-sibling::div")
```

### 5. 位置索引

```python
# 第一个匹配的元素
first = page.locator("xpath=(//div)[1]")

# 最后一个匹配的元素
last = page.locator("xpath=(//div)[last()]")

# 倒数第二个
second_last = page.locator("xpath=(//div)[last()-1]")

# 第 n 个元素（例如第3个）
third = page.locator("xpath=(//div)[3]")
```

### 6. 复杂条件

```python
# 多条件组合
element = page.locator("xpath=//div[@class='item' and @data-id='123']")

# 或者条件
element = page.locator("xpath=//div[@class='item' or @class='box']")

# 不包含某个 class
element = page.locator("xpath=//div[not(@class='disabled')]")
```

---

## 🔧 实际应用示例

### 示例 1：查找搜索框并输入

```python
# 查找搜索框
search_input = page.locator("xpath=//input[@type='text' and contains(@placeholder, '搜索')]")

# 输入文本
search_input.fill("关键词")

# 点击搜索按钮
search_button = page.locator("xpath=//button[text()='搜索']")
search_button.click()
```

### 示例 2：查找表格数据

```python
# 查找表格行
rows = page.locator("xpath=//table[@id='dataTable']//tr")

# 遍历每行
for i in range(rows.count()):
    row = rows.nth(i)

    # 获取第3列的文本
    cell_text = row.locator("xpath=./td[3]").text_content()
    print(f"第 {i+1} 行，第3列: {cell_text}")
```

### 示例 3：查找登录表单

```python
# 查找用户名输入框
username = page.locator("xpath=//input[@name='username' or @id='username']")
username.fill("用户名")

# 查找密码输入框
password = page.locator("xpath=//input[@type='password']")
password.fill("密码")

# 查找并点击登录按钮
login_btn = page.locator("xpath=//button[@type='submit' and contains(text(), '登录')]")
login_btn.click()
```

### 示例 4：查找导航菜单

```python
# 查找包含特定文本的菜单项
menu_items = page.locator("xpath=//nav//a[contains(text(), '关于')]")

if menu_items.count() > 0:
    menu_items.first.click()
```

### 示例 5：动态加载内容等待

```python
# 等待特定元素出现
page.wait_for_selector("xpath=//div[@class='content' and contains(text(), '加载完成')]")

# 然后查找元素
content = page.locator("xpath=//div[@class='content']")
```

---

## 🎨 XPath 与其他选择器的对比

| 选择器类型 | 语法   | 示例                                         |
| ---------- | ------ | -------------------------------------------- |
| CSS 选择器 | CSS    | `page.locator("div.menu")`                   |
| XPath      | xpath: | `page.locator("xpath=//div[@class='menu']")` |
| 文本选择器 | text=  | `page.locator("text=登录")`                  |
| ID 选择器  | #      | `page.locator("#header")`                    |
| 类选择器   | .      | `page.locator(".menu")`                      |

---

## 💡 最佳实践

### 1. 优先使用简单选择器

```python
# 推荐：简单的选择器更易读
page.locator("div.menu")

# 避免：过度复杂的 XPath
page.locator("xpath=//body/div[@class='container']/div[@class='header']/nav[@class='menu']")
```

### 2. 使用相对 XPath

```python
# 不推荐：绝对路径
page.locator("xpath=/html/body/div/div/a")

# 推荐：相对路径
page.locator("xpath=//a")
```

### 3. 组合使用多种选择器

```python
# 先用 CSS 找到容器
container = page.locator("div.container")

# 再用 XPath 查找子元素
items = container.locator("xpath=.//a[@class='item']")
```

### 4. 处理元素不存在的情况

```python
try:
    element = page.locator("xpath=//button[@id='submit']")

    if element.count() > 0:
        element.first.click()
    else:
        print("元素不存在")
except Exception as e:
    print(f"错误: {e}")
```

---

## 🛠️ 调试 XPath 表达式

### 方法 1：在浏览器控制台测试

```javascript
// 在浏览器控制台中输入
$x("//div[@class='menu']");
```

### 方法 2：使用 Playwright Inspector

```bash
# 使用 headed 模式运行
playwright codegen

# 或设置环境变量
PWDEBUG=1 pytest test.py
```

### 方法 3：打印元素信息

```python
element = page.locator("xpath=//div")
print(f"找到 {element.count()} 个元素")

# 获取第一个元素的文本
if element.count() > 0:
    print(element.first.text_content())
```

---

## 📚 常用 XPath 表达式速查

```python
# 基础
"xpath=//div"                           # 所有 div
"xpath=//div[@class='name']"             # 特定 class
"xpath=//div[@id='name']"                # 特定 id
"xpath=//input[@type='text']"            # 特定 type

# 文本匹配
"xpath=//button[text()='登录']"          # 精确匹配
"xpath=//a[contains(text(), '关于')]"   # 包含文本
"xpath=//div[starts-with(text(), '前缀')]"  # 以...开头
"xpath=//div[ends-with(text(), '后缀')]"   # 以...结尾

# 位置
"xpath=(//div)[1]"                       # 第一个
"xpath=(//div)[last()]"                  # 最后一个
"xpath=(//div)[3]"                       # 第3个

# 属性
"xpath=//a[@href]"                      # 有 href 属性
"xpath=//input[@disabled]"              # 有 disabled 属性
"xpath=//div[@class='active'][@id='main']"  # 多属性

# 关系
"xpath=//div//a"                        # 所有子元素 a
"xpath=//div/a"                         # 直接子元素 a
"xpath=//a/.."                          # 父元素
"xpath=//h1/following-sibling::div"     # 后续兄弟元素

# 组合
"xpath=//div[@class='item' and @data-id='1']"  # 且
"xpath=//div[@class='a' or @class='b']"        # 或
"xpath=//div[not(@class='disabled')]"          # 非
```

---

## 🔍 在你的代码中使用

修改后的 `chinadrugtrials/main.py` 已包含 XPath 使用示例：

```python
# 使用 XPath 查找元素
elements = page.locator("xpath=//div[@class='menu']")

# 查找包含特定文本的链接
test_links = page.locator("xpath=//a[contains(text(), '试验')]")

# 获取元素数量
count = elements.count()
```

---

## ✅ 总结

XPath 是 Playwright 中强大而灵活的元素定位方式：

✅ **支持**: 复杂的元素查找逻辑  
✅ **灵活**: 可以通过文本、属性、位置等多种方式定位  
✅ **强大**: 支持各种条件和关系查询

**推荐使用场景**:

- 需要根据文本内容查找元素
- 复杂的元素层级关系
- 需要通过多个属性组合定位
- CSS 选择器无法满足需求时
