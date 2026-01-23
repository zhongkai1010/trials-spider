"""使 `python -m workers.investigator` 可执行，委托给 main.main。"""

from .main import main

if __name__ == "__main__":
    main()
