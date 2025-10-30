"""
Redis 操作公共库
提供 Redis 连接管理和常用操作封装
"""

import json
import logging
from typing import Any, Optional, Union, List, Dict, Set

try:
    import redis
    from redis.connection import ConnectionPool
except ImportError:
    raise ImportError("请先安装 redis 库: pip install redis")

# 配置日志
logger = logging.getLogger(__name__)


class RedisClient:
    """Redis 客户端封装类"""

    _instance: Optional["RedisClient"] = None
    _pool: Optional[ConnectionPool] = None

    def __new__(
        cls,
        host="localhost",
        port=6379,
        db=0,
        password=None,
        decode_responses=True,
        max_connections=50,
        **kwargs,
    ):
        """单例模式，确保只有一个 Redis 连接池"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(
        self,
        host="localhost",
        port=6379,
        db=0,
        password=None,
        decode_responses=True,
        max_connections=50,
        **kwargs,
    ):
        """初始化 Redis 客户端

        Args:
            host: Redis 服务器地址
            port: Redis 服务器端口
            db: 数据库编号
            password: 密码
            decode_responses: 是否自动解码响应为字符串
            max_connections: 连接池最大连接数
            **kwargs: 其他 redis.ConnectionPool 参数
        """
        if self._initialized:
            return

        try:
            # 创建连接池
            self._pool = ConnectionPool(
                host=host,
                port=port,
                db=db,
                password=password,
                decode_responses=decode_responses,
                max_connections=max_connections,
                **kwargs,
            )

            # 创建 Redis 客户端
            self._client = redis.Redis(connection_pool=self._pool)

            # 测试连接
            self._client.ping()

            self._initialized = True
            logger.info(f"Redis 连接成功: {host}:{port}/{db}")

        except Exception as e:
            logger.error(f"Redis 连接失败: {e}")
            raise

    @property
    def client(self) -> redis.Redis:
        """获取 Redis 客户端实例"""
        if not self._initialized:
            raise RuntimeError("Redis 客户端未初始化")
        return self._client

    # ============ 基本操作 ============

    def exists(self, key: str) -> bool:
        """检查 key 是否存在

        Args:
            key: 键名

        Returns:
            bool: 是否存在
        """
        try:
            return bool(self.client.exists(key))
        except Exception as e:
            logger.error(f"检查 key 是否存在失败: {key}, 错误: {e}")
            return False

    def delete(self, *keys: str) -> int:
        """删除一个或多个 key

        Args:
            *keys: 要删除的键名

        Returns:
            int: 删除的 key 数量
        """
        try:
            return self.client.delete(*keys)
        except Exception as e:
            logger.error(f"删除 key 失败: {keys}, 错误: {e}")
            return 0

    def expire(self, key: str, seconds: int) -> bool:
        """设置 key 的过期时间（秒）

        Args:
            key: 键名
            seconds: 过期秒数

        Returns:
            bool: 是否设置成功
        """
        try:
            return bool(self.client.expire(key, seconds))
        except Exception as e:
            logger.error(f"设置过期时间失败: {key}, 错误: {e}")
            return False

    def expire_at(self, key: str, timestamp: float) -> bool:
        """设置 key 的过期时间（时间戳）

        Args:
            key: 键名
            timestamp: Unix 时间戳

        Returns:
            bool: 是否设置成功
        """
        try:
            return bool(self.client.expireat(key, timestamp))
        except Exception as e:
            logger.error(f"设置过期时间失败: {key}, 错误: {e}")
            return False

    def ttl(self, key: str) -> int:
        """获取 key 的剩余过期时间（秒）

        Args:
            key: 键名

        Returns:
            int: 剩余秒数，-1 表示永不过期，-2 表示 key 不存在
        """
        try:
            return self.client.ttl(key)
        except Exception as e:
            logger.error(f"获取 TTL 失败: {key}, 错误: {e}")
            return -2

    def keys(self, pattern: str = "*") -> List[str]:
        """获取匹配 pattern 的所有 key

        Args:
            pattern: 匹配模式，如 'user:*'

        Returns:
            List[str]: 匹配的 key 列表
        """
        try:
            return list(self.client.keys(pattern))
        except Exception as e:
            logger.error(f"获取 keys 失败: {pattern}, 错误: {e}")
            return []

    def scan(
        self, cursor: int = 0, match: Optional[str] = None, count: int = 100
    ) -> tuple:
        """扫描 keys（推荐使用，避免阻塞）

        Args:
            cursor: 游标
            match: 匹配模式
            count: 每次扫描的数量

        Returns:
            tuple: (新游标, key 列表)
        """
        try:
            return self.client.scan(cursor=cursor, match=match, count=count)
        except Exception as e:
            logger.error(f"扫描 keys 失败, 错误: {e}")
            return (0, [])

    # ============ 字符串操作 ============

    def get(self, key: str) -> Optional[str]:
        """获取字符串值

        Args:
            key: 键名

        Returns:
            str: 值，如果不存在返回 None
        """
        try:
            return self.client.get(key)
        except Exception as e:
            logger.error(f"获取值失败: {key}, 错误: {e}")
            return None

    def set(
        self,
        key: str,
        value: Any,
        ex: Optional[int] = None,
        px: Optional[int] = None,
        nx: bool = False,
        xx: bool = False,
    ) -> bool:
        """设置字符串值

        Args:
            key: 键名
            value: 值（自动转换为字符串）
            ex: 过期时间（秒）
            px: 过期时间（毫秒）
            nx: 仅当 key 不存在时设置
            xx: 仅当 key 存在时设置

        Returns:
            bool: 是否设置成功
        """
        try:
            # 如果是字典或列表，转换为 JSON 字符串
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            else:
                value = str(value)

            return bool(self.client.set(key, value, ex=ex, px=px, nx=nx, xx=xx))
        except Exception as e:
            logger.error(f"设置值失败: {key}, 错误: {e}")
            return False

    def get_json(self, key: str) -> Optional[Union[dict, list]]:
        """获取 JSON 格式的值

        Args:
            key: 键名

        Returns:
            dict/list: JSON 对象，如果不存在或格式错误返回 None
        """
        try:
            value = self.get(key)
            if value is None:
                return None
            return json.loads(value)
        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {key}, 错误: {e}")
            return None
        except Exception as e:
            logger.error(f"获取 JSON 值失败: {key}, 错误: {e}")
            return None

    def set_json(
        self, key: str, value: Union[dict, list], ex: Optional[int] = None
    ) -> bool:
        """设置 JSON 格式的值

        Args:
            key: 键名
            value: JSON 对象（字典或列表）
            ex: 过期时间（秒）

        Returns:
            bool: 是否设置成功
        """
        try:
            json_str = json.dumps(value, ensure_ascii=False)
            return self.set(key, json_str, ex=ex)
        except Exception as e:
            logger.error(f"设置 JSON 值失败: {key}, 错误: {e}")
            return False

    def incr(self, key: str, amount: int = 1) -> Optional[int]:
        """增加 key 的值

        Args:
            key: 键名
            amount: 增加的数量

        Returns:
            int: 增加后的值，失败返回 None
        """
        try:
            return self.client.incr(key, amount)
        except Exception as e:
            logger.error(f"自增失败: {key}, 错误: {e}")
            return None

    def decr(self, key: str, amount: int = 1) -> Optional[int]:
        """减少 key 的值

        Args:
            key: 键名
            amount: 减少的数量

        Returns:
            int: 减少后的值，失败返回 None
        """
        try:
            return self.client.decr(key, amount)
        except Exception as e:
            logger.error(f"自减失败: {key}, 错误: {e}")
            return None

    # ============ 列表操作 ============

    def lpush(self, key: str, *values: Any) -> Optional[int]:
        """从列表左边添加元素

        Args:
            key: 键名
            *values: 要添加的值

        Returns:
            int: 列表长度，失败返回 None
        """
        try:
            values_str = [str(v) for v in values]
            return self.client.lpush(key, *values_str)
        except Exception as e:
            logger.error(f"左推入列表失败: {key}, 错误: {e}")
            return None

    def rpush(self, key: str, *values: Any) -> Optional[int]:
        """从列表右边添加元素

        Args:
            key: 键名
            *values: 要添加的值

        Returns:
            int: 列表长度，失败返回 None
        """
        try:
            values_str = [str(v) for v in values]
            return self.client.rpush(key, *values_str)
        except Exception as e:
            logger.error(f"右推入列表失败: {key}, 错误: {e}")
            return None

    def lpop(self, key: str) -> Optional[str]:
        """从列表左边弹出元素

        Args:
            key: 键名

        Returns:
            str: 弹出的值，列表为空返回 None
        """
        try:
            return self.client.lpop(key)
        except Exception as e:
            logger.error(f"左弹出列表失败: {key}, 错误: {e}")
            return None

    def rpop(self, key: str) -> Optional[str]:
        """从列表右边弹出元素

        Args:
            key: 键名

        Returns:
            str: 弹出的值，列表为空返回 None
        """
        try:
            return self.client.rpop(key)
        except Exception as e:
            logger.error(f"右弹出列表失败: {key}, 错误: {e}")
            return None

    def llen(self, key: str) -> int:
        """获取列表长度

        Args:
            key: 键名

        Returns:
            int: 列表长度
        """
        try:
            return self.client.llen(key)
        except Exception as e:
            logger.error(f"获取列表长度失败: {key}, 错误: {e}")
            return 0

    def lrange(self, key: str, start: int = 0, end: int = -1) -> List[str]:
        """获取列表范围内的元素

        Args:
            key: 键名
            start: 起始索引
            end: 结束索引

        Returns:
            List[str]: 元素列表
        """
        try:
            return list(self.client.lrange(key, start, end))
        except Exception as e:
            logger.error(f"获取列表范围失败: {key}, 错误: {e}")
            return []

    # ============ 哈希操作 ============

    def hset(self, key: str, field: str, value: Any) -> bool:
        """设置哈希字段值

        Args:
            key: 键名
            field: 字段名
            value: 字段值

        Returns:
            bool: 是否设置成功
        """
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            else:
                value = str(value)
            return bool(self.client.hset(key, field, value))
        except Exception as e:
            logger.error(f"设置哈希字段失败: {key}.{field}, 错误: {e}")
            return False

    def hget(self, key: str, field: str) -> Optional[str]:
        """获取哈希字段值

        Args:
            key: 键名
            field: 字段名

        Returns:
            str: 字段值，不存在返回 None
        """
        try:
            return self.client.hget(key, field)
        except Exception as e:
            logger.error(f"获取哈希字段失败: {key}.{field}, 错误: {e}")
            return None

    def hgetall(self, key: str) -> Dict[str, str]:
        """获取哈希所有字段和值

        Args:
            key: 键名

        Returns:
            Dict[str, str]: 字段和值的字典
        """
        try:
            return self.client.hgetall(key)
        except Exception as e:
            logger.error(f"获取所有哈希字段失败: {key}, 错误: {e}")
            return {}

    def hdel(self, key: str, *fields: str) -> int:
        """删除哈希字段

        Args:
            key: 键名
            *fields: 要删除的字段名

        Returns:
            int: 删除的字段数量
        """
        try:
            return self.client.hdel(key, *fields)
        except Exception as e:
            logger.error(f"删除哈希字段失败: {key}, 错误: {e}")
            return 0

    def hexists(self, key: str, field: str) -> bool:
        """检查哈希字段是否存在

        Args:
            key: 键名
            field: 字段名

        Returns:
            bool: 是否存在
        """
        try:
            return bool(self.client.hexists(key, field))
        except Exception as e:
            logger.error(f"检查哈希字段失败: {key}.{field}, 错误: {e}")
            return False

    def hkeys(self, key: str) -> List[str]:
        """获取哈希所有字段名

        Args:
            key: 键名

        Returns:
            List[str]: 字段名列表
        """
        try:
            return list(self.client.hkeys(key))
        except Exception as e:
            logger.error(f"获取哈希字段名失败: {key}, 错误: {e}")
            return []

    def hvals(self, key: str) -> List[str]:
        """获取哈希所有字段值

        Args:
            key: 键名

        Returns:
            List[str]: 字段值列表
        """
        try:
            return list(self.client.hvals(key))
        except Exception as e:
            logger.error(f"获取哈希字段值失败: {key}, 错误: {e}")
            return []

    def hmset(self, key: str, mapping: Dict[str, Any]) -> bool:
        """批量设置哈希字段

        Args:
            key: 键名
            mapping: 字段和值的字典

        Returns:
            bool: 是否设置成功
        """
        try:
            # 转换值为字符串
            str_mapping = {}
            for k, v in mapping.items():
                if isinstance(v, (dict, list)):
                    str_mapping[k] = json.dumps(v, ensure_ascii=False)
                else:
                    str_mapping[k] = str(v)
            return bool(self.client.hmset(key, str_mapping))
        except Exception as e:
            logger.error(f"批量设置哈希字段失败: {key}, 错误: {e}")
            return False

    # ============ 集合操作 ============

    def sadd(self, key: str, *values: Any) -> Optional[int]:
        """向集合添加成员

        Args:
            key: 键名
            *values: 要添加的值

        Returns:
            int: 添加的成员数量，失败返回 None
        """
        try:
            values_str = [str(v) for v in values]
            return self.client.sadd(key, *values_str)
        except Exception as e:
            logger.error(f"集合添加成员失败: {key}, 错误: {e}")
            return None

    def srem(self, key: str, *values: Any) -> Optional[int]:
        """从集合删除成员

        Args:
            key: 键名
            *values: 要删除的值

        Returns:
            int: 删除的成员数量，失败返回 None
        """
        try:
            values_str = [str(v) for v in values]
            return self.client.srem(key, *values_str)
        except Exception as e:
            logger.error(f"集合删除成员失败: {key}, 错误: {e}")
            return None

    def smembers(self, key: str) -> Set[str]:
        """获取集合所有成员

        Args:
            key: 键名

        Returns:
            Set[str]: 成员集合
        """
        try:
            return self.client.smembers(key)
        except Exception as e:
            logger.error(f"获取集合成员失败: {key}, 错误: {e}")
            return set()

    def sismember(self, key: str, value: Any) -> bool:
        """检查值是否是集合成员

        Args:
            key: 键名
            value: 要检查的值

        Returns:
            bool: 是否是成员
        """
        try:
            return bool(self.client.sismember(key, str(value)))
        except Exception as e:
            logger.error(f"检查集合成员失败: {key}, 错误: {e}")
            return False

    def scard(self, key: str) -> int:
        """获取集合成员数量

        Args:
            key: 键名

        Returns:
            int: 成员数量
        """
        try:
            return self.client.scard(key)
        except Exception as e:
            logger.error(f"获取集合大小失败: {key}, 错误: {e}")
            return 0

    # ============ 有序集合操作 ============

    def zadd(self, key: str, mapping: Dict[str, float]) -> Optional[int]:
        """向有序集合添加成员

        Args:
            key: 键名
            mapping: 成员和分数的字典

        Returns:
            int: 添加的成员数量，失败返回 None
        """
        try:
            return self.client.zadd(key, mapping)
        except Exception as e:
            logger.error(f"有序集合添加成员失败: {key}, 错误: {e}")
            return None

    def zscore(self, key: str, member: str) -> Optional[float]:
        """获取有序集合成员的分数

        Args:
            key: 键名
            member: 成员名

        Returns:
            float: 分数，不存在返回 None
        """
        try:
            return self.client.zscore(key, member)
        except Exception as e:
            logger.error(f"获取有序集合分数失败: {key}.{member}, 错误: {e}")
            return None

    def zrange(
        self, key: str, start: int = 0, end: int = -1, withscores: bool = False
    ) -> List:
        """获取有序集合范围内的成员

        Args:
            key: 键名
            start: 起始索引
            end: 结束索引
            withscores: 是否包含分数

        Returns:
            List: 成员列表（如果 withscores=True 则包含分数）
        """
        try:
            return list(self.client.zrange(key, start, end, withscores=withscores))
        except Exception as e:
            logger.error(f"获取有序集合范围失败: {key}, 错误: {e}")
            return []

    def zrevrange(
        self, key: str, start: int = 0, end: int = -1, withscores: bool = False
    ) -> List:
        """获取有序集合范围内的成员（倒序）

        Args:
            key: 键名
            start: 起始索引
            end: 结束索引
            withscores: 是否包含分数

        Returns:
            List: 成员列表（如果 withscores=True 则包含分数）
        """
        try:
            return list(self.client.zrevrange(key, start, end, withscores=withscores))
        except Exception as e:
            logger.error(f"获取有序集合范围（倒序）失败: {key}, 错误: {e}")
            return []

    def zcard(self, key: str) -> int:
        """获取有序集合成员数量

        Args:
            key: 键名

        Returns:
            int: 成员数量
        """
        try:
            return self.client.zcard(key)
        except Exception as e:
            logger.error(f"获取有序集合大小失败: {key}, 错误: {e}")
            return 0

    # ============ 批量操作 ============

    def pipeline(self):
        """创建管道对象，用于批量操作

        Returns:
            redis.client.Pipeline: 管道对象
        """
        return self.client.pipeline()

    def mget(self, *keys: str) -> List[Optional[str]]:
        """批量获取值

        Args:
            *keys: 键名列表

        Returns:
            List[Optional[str]]: 值列表
        """
        try:
            return self.client.mget(keys)
        except Exception as e:
            logger.error(f"批量获取值失败: {keys}, 错误: {e}")
            return [None] * len(keys)

    def mset(self, mapping: Dict[str, Any]) -> bool:
        """批量设置值

        Args:
            mapping: 键值对字典

        Returns:
            bool: 是否设置成功
        """
        try:
            # 转换值为字符串
            str_mapping = {}
            for k, v in mapping.items():
                if isinstance(v, (dict, list)):
                    str_mapping[k] = json.dumps(v, ensure_ascii=False)
                else:
                    str_mapping[k] = str(v)
            return bool(self.client.mset(str_mapping))
        except Exception as e:
            logger.error(f"批量设置值失败, 错误: {e}")
            return False

    # ============ 其他操作 ============

    def flushdb(self) -> bool:
        """清空当前数据库（慎用）

        Returns:
            bool: 是否清空成功
        """
        try:
            return bool(self.client.flushdb())
        except Exception as e:
            logger.error(f"清空数据库失败, 错误: {e}")
            return False

    def ping(self) -> bool:
        """测试连接

        Returns:
            bool: 连接是否正常
        """
        try:
            return self.client.ping()
        except Exception as e:
            logger.error(f"Ping 失败, 错误: {e}")
            return False

    def close(self):
        """关闭连接池"""
        try:
            if self._pool:
                self._pool.disconnect()
                logger.info("Redis 连接池已关闭")
        except Exception as e:
            logger.error(f"关闭连接池失败: {e}")


# ============ 便捷函数 ============


def get_redis_client(
    host="localhost",
    port=6379,
    db=0,
    password=None,
    decode_responses=True,
    max_connections=50,
    **kwargs,
) -> RedisClient:
    """获取 Redis 客户端实例（便捷函数）

    Args:
        host: Redis 服务器地址
        port: Redis 服务器端口
        db: 数据库编号
        password: 密码
        decode_responses: 是否自动解码响应为字符串
        max_connections: 连接池最大连接数
        **kwargs: 其他 redis.ConnectionPool 参数

    Returns:
        RedisClient: Redis 客户端实例
    """
    return RedisClient(
        host=host,
        port=port,
        db=db,
        password=password,
        decode_responses=decode_responses,
        max_connections=max_connections,
        **kwargs,
    )


# 使用示例
if __name__ == "__main__":
    # 初始化客户端
    redis_client = get_redis_client(host="localhost", port=6379, db=0)

    # 字符串操作
    redis_client.set("user:1:name", "Alice")
    print(redis_client.get("user:1:name"))  # 输出: Alice

    # 设置过期时间
    redis_client.set("token:abc123", "some_token", ex=3600)  # 1小时后过期

    # JSON 操作
    user_data = {"id": 1, "name": "Bob", "age": 30}
    redis_client.set_json("user:1:data", user_data)
    print(
        redis_client.get_json("user:1:data")
    )  # 输出: {'id': 1, 'name': 'Bob', 'age': 30}

    # 哈希操作
    redis_client.hset("user:2", "name", "Charlie")
    redis_client.hset("user:2", "age", "25")
    print(redis_client.hgetall("user:2"))  # 输出: {'name': 'Charlie', 'age': '25'}

    # 列表操作
    redis_client.lpush("tasks", "task1", "task2", "task3")
    print(redis_client.lrange("tasks", 0, -1))  # 输出: ['task3', 'task2', 'task1']

    # 集合操作
    redis_client.sadd("tags", "python", "redis", "database")
    print(redis_client.smembers("tags"))  # 输出: {'python', 'redis', 'database'}

    # 有序集合操作
    redis_client.zadd("leaderboard", {"player1": 100, "player2": 200, "player3": 150})
    print(redis_client.zrevrange("leaderboard", 0, -1, withscores=True))  # 降序排列

    # 批量操作（使用管道）
    pipe = redis_client.pipeline()
    pipe.set("key1", "value1")
    pipe.set("key2", "value2")
    pipe.set("key3", "value3")
    pipe.execute()
