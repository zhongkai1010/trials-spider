"""使 `python -m workers.country_code` 可执行，委托给 main.main."""

from .main import main

if __name__ == "__main__":
    main()
