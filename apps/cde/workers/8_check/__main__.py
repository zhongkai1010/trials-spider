"""CDE 文件完整性检查 worker 模块入口

允许通过 python -m workers.check 运行此 worker。
"""

from .main import main

if __name__ == "__main__":
    main()
