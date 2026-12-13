"""文档对账（thin wrapper，逻辑在 fileguard/docs_audit.py）。

自检里已经跑这一项了；这个脚本是给"只想对账、不想跑全套"的时候用的。

用法：
    python tools/check_docs.py
    python tools/check_docs.py --checks 9      # 顺带核自检项数

退出码：0 一致 / 1 有出入 / 2 文档读不到
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fileguard import docs_audit  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="文档里的数字与代码对账")
    ap.add_argument("--checks", type=int, default=None, help="自检项数（不给就不核这一项）")
    args = ap.parse_args()

    rep = docs_audit.audit(ROOT, checks=args.checks)
    print(docs_audit.render(rep))
    return rep.code


if __name__ == "__main__":
    sys.exit(main())
