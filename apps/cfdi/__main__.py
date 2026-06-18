"""使 `python -m apps.cfdi` 可执行，委托给 main。"""

import runpy

if __name__ == "__main__":
    runpy.run_module("apps.cfdi.main", run_name="__main__")
