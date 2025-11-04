# Python 面向对象编程说明

## 📖 目录

- [什么是面向对象编程](#什么是面向对象编程)
- [类的定义](#类的定义)
- [对象的创建过程](#对象的创建过程)
- [__new__ 方法](#__new__-方法)
- [__init__ 方法](#__init__-方法)
- [创建类对象](#创建类对象)
- [类的使用](#类的使用)
- [实际案例](#实际案例)
- [总结](#总结)

---

## 📝 什么是面向对象编程

**面向对象编程（OOP - Object-Oriented Programming）** 是一种编程范式，它将数据和操作数据的方法组织在一起，形成"对象"。

### 核心概念

- **类（Class）**：定义对象的模板和蓝图
- **对象（Object/Instance）**：根据类创建的具体实例
- **属性（Attribute）**：对象的数据
- **方法（Method）**：对象的操作

### 基本示例

```python
# 定义一个类
class Dog:
    # 类属性（所有实例共享）
    species = "Canis familiaris"
    
    def __init__(self, name, age):
        # 实例属性（每个对象独有）
        self.name = name
        self.age = age
    
    # 实例方法
    def bark(self):
        return f"{self.name} says: Woof!"
    
    def get_info(self):
        return f"{self.name} is {self.age} years old"

# 创建对象（实例化）
my_dog = Dog("旺财", 3)

# 使用对象
print(my_dog.bark())          # 输出: 旺财 says: Woof!
print(my_dog.get_info())       # 输出: 旺财 is 3 years old
print(my_dog.species)         # 输出: Canis familiaris
```

---

## 📝 类的定义

### 基本语法

```python
class ClassName:
    """类的文档字符串"""
    
    # 类属性
    class_variable = "value"
    
    # 初始化方法
    def __init__(self, param1, param2):
        # 实例属性
        self.param1 = param1
        self.param2 = param2
    
    # 实例方法
    def method_name(self):
        # 方法体
        pass
```

### 类名规范

- 使用**大驼峰命名法**（PascalCase）
- 每个单词首字母大写，不使用下划线
- 例如：`UserAccount`、`DatabaseConnection`、`RedisClient`

```python
# ✅ 正确的类名
class UserAccount:
    pass

class DatabaseConnection:
    pass

# ❌ 不推荐的类名
class user_account:  # 应使用大驼峰
    pass

class database_connection:  # 应使用大驼峰
    pass
```

---

## 📝 对象的创建过程

当我们执行 `obj = MyClass()` 时，Python 内部发生了以下过程：

```
1. 调用 __new__ 方法
   ↓
   创建对象实例（分配内存）
   ↓
2. 调用 __init__ 方法
   ↓
   初始化对象属性
   ↓
3. 返回对象引用
```

### 详细流程

```python
class Example:
    def __new__(cls, *args, **kwargs):
        print("1. 正在创建对象...")
        # 创建对象实例
        instance = super().__new__(cls)
        print("2. 对象已创建")
        return instance
    
    def __init__(self, value):
        print("3. 正在初始化对象...")
        self.value = value
        print("4. 对象初始化完成")

# 创建对象
obj = Example(100)

# 输出顺序：
# 1. 正在创建对象...
# 2. 对象已创建
# 3. 正在初始化对象...
# 4. 对象初始化完成
```

---

## 📝 __new__ 方法

### 作用

**`__new__`** 是一个**类方法**（实际上是静态方法），负责**创建对象实例**并返回它。

### 关键特点

1. **最先调用**：在 `__init__` 之前执行
2. **必须返回对象**：返回创建的实例，否则 `__init__` 不会被调用
3. **控制实例化**：可以决定是否创建新实例（单例模式）

### 方法签名

```python
def __new__(cls, *args, **kwargs):
    # cls: 类本身（注意是 cls，不是 self）
    # *args, **kwargs: 接收传递给构造函数的参数
    instance = super().__new__(cls)  # 创建实例
    return instance  # 必须返回实例
```

### 基本示例

```python
class Person:
    def __new__(cls, name, age):
        print(f"创建 Person 对象: {name}")
        # 必须调用父类的 __new__ 来创建实例
        instance = super().__new__(cls)
        return instance
    
    def __init__(self, name, age):
        print(f"初始化 Person 对象: {name}")
        self.name = name
        self.age = age

# 创建对象
person = Person("张三", 25)

# 输出：
# 创建 Person 对象: 张三
# 初始化 Person 对象: 张三
```

### 单例模式示例

**单例模式**确保类只有一个实例：

```python
class Singleton:
    _instance = None
    
    def __new__(cls, *args, **kwargs):
        # 如果还没有创建过实例，就创建一个
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        # 如果已经存在，直接返回已有的实例
        return cls._instance
    
    def __init__(self, value):
        # 只在第一次创建时初始化
        if not hasattr(self, 'initialized'):
            self.value = value
            self.initialized = True

# 测试
obj1 = Singleton("第一个")
obj2 = Singleton("第二个")

print(obj1.value)  # 输出: باش
print(obj2.value)  # 输出: 第一个（注意：不是"第二个"）
print(obj1 is obj2)  # 输出: True（是同一个对象）
```

### 实际应用案例

在项目中的 `common/redis.py` 就使用了 `__new__` 实现单例：

```python
class RedisClient:
    _instance = None
    _pool = None
    
    def __new__(cls, host='localhost', port=6379, db=0, 
                password=None, decode_responses=True, 
                max_connections=50, **kwargs):
        """单例模式，确保只有一个 Redis 连接池"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, host='localhost', port=6379, db=0, 
                 password=None, decode_responses=True, 
                 max_connections=50, **kwargs):
        if self._initialized:
            return  # 已经初始化过，直接返回
        
        # 创建连接池等初始化操作
        self._pool = ConnectionPool(...)
        self._client = redis.Redis(connection_pool=self._pool)
        self._initialized = True
```

这样做的好处：
- 多个地方创建 `RedisClient` 时，共享同一个连接池
- 节省资源，避免重复创建连接

---

## 📝 __init__ 方法

### 作用

**`__init__`** 是一个**实例方法**，负责**初始化对象属性**。

### 关键特点

1. **自动调用**：创建对象后自动执行
2. **不返回值**：必须返回 `None`（Python 会自动处理）
3. **初始化属性**：设置对象的初始状态

### 方法签名

```python
def __init__(self, param1, param2, ...):
    # self: 指向实例本身（必须作为第一个参数）
    # param1, param2, ...: 初始化参数
    self.attr1 = param1
    self.attr2 = param2
```

### 基本示例

```python
class Student:
    def __init__(self, name, student_id, age=18):
        # 初始化实例属性
        self.name = name
        self.student_id = student_id
        self.age = age
        self.grades = []  # 初始化为空列表
    
    def add_grade(self, grade):
        self.grades.append(grade)
    
    def get_average(self):
        if not self.grades:
            return 0
        return sum(self.grades) / len(self.grades)

# 创建对象并初始化
student1 = Student("李四", "S001", 20)
student2 = Student("王五", "S002")  # age 使用默认值 18

student1.add_grade(85)
student1.add_grade(90)
student1.add_grade(78)

print(f"{student1.name} 的平均分: {student1.get_average()}")  # 84.33
```

### 使用默认参数

```python
class Rectangle:
    def __init__(self, width, height=10):
        """
        Args:
            width: 宽度（必需）
            height: 高度（可选，默认 10）
        """
        self.width = width
        self.height = height
    
    def area(self):
        return self.width * self.height

# 使用默认参数
rect1 = Rectangle(5)                      # height 使用默认值 10
rect2 = Rectangle(5, 8)  # 指定 height 为 8

print(rect1.area())  # 50 (5 * 10)
print(rect2.area())  # 40 (5 * 8)
```

### 属性验证

```python
class BankAccount:
    def __init__(self, account_number, initial_balance=0):
        # 验证参数
        if initial_balance < 0:
            raise ValueError("初始余额不能为负数")
        
        self.account_number = account_number
        self.balance = initial_balance
    
    def deposit(self, amount):
        if amount <= 0:
            raise ValueError("存款金额必须大于 0")
        self.balance += amount
    
    def withdraw(self, amount):
        if amount <= 0:
            raise ValueError("取款金额必须大于 0")
        if amount > self.balance:
            raise ValueError("余额不足")
        self.balance -= amount

# 使用
account = BankAccount("ACC001", 1000)
account.deposit(500)
print(account.balance)  # 1500
```

---

## 📝 创建类对象

### 基本创建方式

```python
class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    
    def distance(self, other):
        dx = self.x - other.x
        dy = self.y - other.y
        return (dx**2 + dy**2)**0.5

# 方式 1: 直接调用类（最常用）
point1 = Point(3, 4)
point2 = Point(0, 0)

distance = point1.distance(point2)
print(distance)  # 5.0
```

### 多种创建方式

#### 1. 直接实例化（推荐）

```python
obj = MyClass(arg1, arg2)
```

#### 2. 使用类型构造函数

```python
# 使用 type() 动态创建对象（不常用）
obj = type('MyClass', (object,), {})(arg1, arg2)
```

#### 3. 工厂函数

```python
class User:
    def __init__(self, name, email):
        self.name = name
        self.email = email

# 工厂函数
def create_user(name, email, role='user'):
    user = User(name, email)
    user.role = role
    return user

# 使用
user = create_user("张三", "zhangsan@example.com", "admin")
```

### 创建多个对象

```python
class Car:
    def __init__(self, brand, model, year):
        self.brand = brand
        self.model = model
        self.year = year
    
    def info(self):
        return f"{self.year} {self.brand} {self.model}"

# 创建多个对象
cars = [
    Car("Toyota", "Camry", 2020),
    Car("Honda", "Civic", 2021),
    Car("Tesla", "Model 3", 2022)
]

for car in cars:
    print(car.info())
```

---

## 📝 类的使用

### 访问属性和方法

```python
class Book:
    def __init__(self, title, author, pages):
        self.title = title
        self.author = author
        self.pages = pages
        self.read_pages = 0
    
    def read(self, pages):
        self.read_pages += pages
        if self.read_pages >= self.pages:
            print(f"恭喜！你已经读完《{self.title}》")
    
    def progress(self):
        percentage = (self.read_pages / self.pages) * 100
        return f"我已经读了 {percentage:.1f}%"

# 创建对象
book = Book("Python编程", "某作者", 300)

# 访问属性
print(book.title)     # Python编程
print(book.author)    # 某作者
print(book.pages)     # 300

# 调用方法
book.read(50)
print(book.progress())  # 我已经读了 16.7%

book.read(100)
print(book.progress())  # 我已经读了 50.0%
```

### 修改属性

```python
class Student:
    def __init__(self, name, age):
        self.name = name
        self.age = age
        self.grade = "未评级"
    
    def set_grade(self, grade):
        self.grade = grade
    
    def birthday(self):
        self.age += 1
        print(f"{self.name} 过生日了，现在是 {self.age} 岁")

student = Student("小明", 18)
print(student.age)    # 18
print(student.grade)  # 未评级

student.birthday()     # 小明 过生日了，现在是 19 岁
student.set_grade("A")
print(student.grade)  # A
```

### 类属性和实例属性

```python
class Circle:
    # 类属性（所有实例共享）
    pi = 3.14159
    total_circles = 0
    
    def __init__(self, radius):
        # 实例属性（每个对象独有）
        self.radius = radius
        Circle.total_circles += 1  # 通过类名访问类属性
    
    def area(self):
        # 使用类属性
        return Circle.pi * self.radius ** 2
    
    def circumference(self):
        return 2 * Circle.pi * self.radius

# 创建对象
circle1 = Circle(5)
circle2 = Circle(10)

print(circle1.area())           # 78.54
print(circle2.area())           # 314.159

# 通过类名访问类属性
print(Circle.pi)                # 3.14159
print(Circle.total_circles)     # 2

# 通过实例也可以访问类属性
print(circle1.pi)               # 3.14159

# 修改实例的 pi（不影响类属性，会创建实例属性）
circle1.pi = 3.14
print(circle1.pi)               # 3.14（实例属性）
print(Circle.pi)                # 3.14159（类属性未改变）
print(circle2.pi)               # 3.14159（其他实例不受影响）
```

### 方法类型

#### 1. 实例方法（最常用）

```python
class Calculator:
    def __init__(self):
        self.result = 0
    
    def add(self, value):
        # self 是实例方法必须的第一个参数
        self.result += value
        return self
    
    def multiply(self, value):
        self.result *= value
        return self

calc = Calculator()
calc.add(5).multiply(3)
print(calc.result)  # 15
```

#### 2. 类方法

```python
class Person:
    population = 0
    
    def __init__(self, name):
        self.name = name
        Person.population += 1
    
    @classmethod
    def get_population(cls):
        # cls 指向类本身
        return cls.population
    
    @classmethod
    def create_from_string(cls, data_string):
        # 用于创建对象的工厂方法
        name, age = data_string.split(',')
        person = cls(name)
        person.age = int(age)
        return person

# 使用类方法
person1 = Person("Alice")
person2 = Person("Bob")
print(Person.get_population())  # 2

person3 = Person.create_from_string("Charlie,25")
print(person3.name, person3.age)  # Charlie 25
```

#### 3. 静态方法

```python
class MathHelper:
    @staticmethod
    def square(x):
        # 不需要 self 或 cls，像一个普通函数
        return x ** 2
    
    @staticmethod
    def is_even(x):
        return x % 2 == 0

# 使用静态方法
print(MathHelper.square(5))       # 25
print(MathHelper.is_even(4))      # True

# 也可以通过实例调用
helper = MathHelper()
print(helper.square(3))           # 9
```

---

## 📝 实际案例

### 案例 1: 用户管理系统

```python
class User:
    """用户类"""
    total_users = 0
    
    def __init__(self, username, email):
        self.username = username
        self.email = email
        self.is_active = True
        self.created_at = None
        User.total_users += 1
    
    def deactivate(self):
        """停用账户"""
        self.is_active = False
        print(f"{self.username} 的账户已停用")
    
    def activate(self):
        """激活账户"""
        self.is_active = True
        print(f"{self.username} 的账户已激活")
    
    @classmethod
    def get_total_users(cls):
        """获取总用户数"""
        return cls.total_users
    
    def __str__(self):
        """字符串表示"""
        status = "激活" if self.is_active else "停用"
        return f"User(username={self.username}, email={self.email}, status={status})"

# 使用
user1 = User("alice", "alice@example.com")
user2 = User("bob", "bob@example.com")

print(user1)                    # User(username=alice, email=alice@example.com, status=激活)
print(User.get_total_users())   # 2

user1.deactivate()              # alice 的账户已停用
print(user1)                    # User(username=alice, email=alice@example.com, status=停用)
```

### 案例 2: 数据库连接管理器（单例模式）

```python
class DatabaseConnection:
    """数据库连接（单例模式）"""
    _instance = None
    _connection = None
    
    def __new__(cls, host, port, database):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, host, port, database):
        if self._connection is not None:
            return  # 已经初始化过
        
        self.host = host
        self.port = port
        self.database = database
        self._connection = f"连接到 {host}:{port}/{database}"
        print(f"数据库连接已建立: {self._connection}")
    
    def execute(self, query):
        print(f"执行查询: {query}")
        return f"查询结果: {query}"

# 多次创建，只会有一个实例
db1 = DatabaseConnection("localhost", 5432, "mydb")
db2 = DatabaseConnection("localhost", 5432, "mydb")

print(db1 is db2)  # True（同一个对象）

db1.execute("SELECT * FROM users")
```

### 案例 3: 购物车系统

```python
class ShoppingCart:
    """购物车"""
    
    def __init__(self, customer_name):
        self.customer_name = customer_name
        self.items = {}  # {商品名: 数量}
        self.total = 0
    
    def add_item(self, item_name, price, quantity=1):
        """添加商品到购物车"""
        if item_name in self.items:
            self.items[item_name]['quantity'] += quantity
        else:
            self.items[item_name] = {'price': price, 'quantity': quantity}
        
        self._calculate_total()
        print(f"已添加 {quantity} 件 {item_name}")
    
    def remove_item(self, item_name, quantity=1):
        """从购物车移除商品"""
        if item_name in self.items:
            self.items[item_name]['quantity'] -= quantity
            if self.items[item_name]['quantity'] <= 0:
                del self.items[item_name]
            self._calculate_total()
            print(f"已移除 {quantity} 件 {item_name}")
    
    def _calculate_total(self):
        """计算总价（私有方法）"""
        self.total = sum(
            item['price'] * item['quantity'] 
            for item in self.items.values()
        )
    
    def checkout(self):
        """结账"""
        print(f"\n{'='*40}")
        print(f"顾客: {self.customer_name}")
        print(f"{'='*40}")
        for item_name, item_data in self.items.items():
            price = item_data['price']
            quantity = item_data['quantity']
            subtotal = price * quantity
            print(f"{item_name:20} {quantity:3} x ${price:6.2f} = ${subtotal:8.2f}")
        print(f"{'='*40}")
        print(f"总计: ${self.total:.2f}")
        print(f"{'='*40}\n")
    
    def clear(self):
        """清空购物车"""
        self.items = {}
        self.total = 0
        print("购物车已清空")

# 使用
cart = ShoppingCart("张三")
cart.add_item("苹果", 5.99, 3)
cart.add_item("香蕉", 3.50, 2)
cart.add_item("橙子", 4.99, 1)

cart.checkout()

cart.remove_item("苹果", 1)
cart.checkout()
```

---

## 📝 总结

### 关键要点

1. **`__new__` 方法**
   - 负责**创建对象实例**
   - 在 `__init__` 之前执行
   - 必须返回实例对象
   - 常用于实现单例模式

2. **`__init__` 方法**
   - 负责**初始化对象属性**
   - 自动调用，不返回值
   - 设置对象的初始状态

3. **对象创建流程**
   ```
   MyClass() → __new__() → __init__() → 返回对象
   ```

4. **类的使用**
   - 通过 `类名()` 创建对象
   - 使用 `对象.属性` 访问属性
   - 使用 `对象.方法()` 调用方法

### 最佳实践

1. **命名规范**：类名使用大驼峰命名法
2. **文档字符串**：为类和方法添加说明
3. **属性验证**：在 `__init__` 中验证参数
4. **封装性**：使用私有方法（`_method`）隐藏内部实现
5. **单例模式**：需要唯一实例时使用 `__new__` 实现

### 常见错误

```python
# ❌ 错误：忘记在 __new__ 中返回实例
class BadClass:
    def __new__(cls):
        pass  # 没有返回实例，__init__ 不会被调用

# ✅ 正确
class GoodClass:
    def __new__(cls):
        return super().__new__(cls)

# ❌ 错误：__init__ 返回值
class BadClass:
    def __init__(self):
        return "something"  # __init__ 不应该返回值

# ✅ 正确
class GoodClass:
    def __init__(self):
        self.value = 0  # 只初始化属性
```

### 学习建议

1. **从简单开始**：先掌握基本的类定义和 `__init__`
2. **理解对象创建过程**：明白 `__new__` 和 `__init__` 的执行顺序
3. **实践练习**：多写一些实际的项目来应用面向对象
4. **阅读源码**：查看项目中的实际使用案例（如 `common/redis.py`）

---

## 📚 相关资源

- [Python 官方文档 - 类](https://docs.python.org/3/tutorial/classes.html)
- [Python 数据模型 - __new__](https://docs.python.org/3/reference/datamodel.html#object.__new__)
- 项目实际案例：`common/redis.py`（单例模式实现）

---

*最后更新：2024*

