"""APP_NAME: str = "CDE临床试验数据"
"
"""

import sys
from pathlib import Path

# 将 apps/cfdi 目录添加到 Python 路径，使 workers、constants、database、utils 可以作为顶级模块导入
_cfdi_dir = Path(__file__).parent
if str(_cfdi_dir) not in sys.path:
    sys.path.insert(0, str(_cfdi_dir))
