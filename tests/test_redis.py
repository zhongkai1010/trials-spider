import sys
import os
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from common.redis import get_redis_client


def test_redis_basic():
    print("===== 开始: Redis 功能性测试 =====")
    client = get_redis_client(host="127.0.0.1", port=63791, db=15)
    print("清空 15 号数据库...")
    client.flushdb()
    # 字符串
    print("set foo => bar ...")
    client.set("foo", "bar")
    val = client.get("foo")
    print(f"获取 foo = {val}")
    assert val == "bar"
    print("删除 foo ...")
    client.delete("foo")
    print(f"删除后 foo = {client.get('foo')}")
    assert client.get("foo") is None
    # JSON
    value = {"a": 1, "b": 2}
    print(f"set_json(data) = {value}")
    client.set_json("data", value)
    v2 = client.get_json("data")
    print(f"get_json(data) = {v2}")
    assert v2 == value
    client.delete("data")
    # 过期
    print("set expire（ttl=1）...")
    client.set("expire", "t", ex=1)
    time.sleep(1.2)
    expire_value = client.get("expire")
    print(f"过期后 expire = {expire_value}")
    assert expire_value is None
    client.close()
    print("===== 完成: Redis 功能性测试 =====")
