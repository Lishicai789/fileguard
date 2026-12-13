"""校验完整性清单：改没改 / 少没少 / 多没多（thin wrapper）。

三处入口共用 fileguard/integrity.py 的同一份逻辑：
    python -m fileguard verify      ← agent 自己跑
    python verify_manifest.py       ← 收件人命令行
    verify.bat                      ← Windows 双击（会暂停，不会一闪就没）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fileguard.integrity import render, verify


def main() -> int:
    ap = argparse.ArgumentParser(description="校验 MANIFEST.sha256：改没改 / 少没少 / 多没多")
    ap.add_argument("root", nargs="?", default=".", help="要校验的目录，默认当前目录")
    ap.add_argument("--manifest", default=None, help="清单路径，默认 <root>/MANIFEST.sha256")
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()
    result = verify(root, Path(args.manifest).expanduser() if args.manifest else None)
    print(render(result, root))
    return result.code


if __name__ == "__main__":
    sys.exit(main())
