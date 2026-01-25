"""使 `python -m apps.ctr` 可执行，委托给 main.main。"""

from .main import main

if __name__ == "__main__":
    main()
