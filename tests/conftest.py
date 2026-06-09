"""pytest 公共配置：确保项目根在 sys.path，使 `import src.xxx` 在任意工作目录可用。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
