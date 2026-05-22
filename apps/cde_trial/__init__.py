"""CDE临床试验数据采集应用。"""

import sys
from pathlib import Path

_cde_trial_dir = Path(__file__).parent
if str(_cde_trial_dir) not in sys.path:
    sys.path.insert(0, str(_cde_trial_dir))
