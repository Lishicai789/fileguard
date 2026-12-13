"""生成完整性清单（thin wrapper，逻辑在 fileguard/integrity.py）。

用法：
    python make_manifest.py [--root .] [--out 清单路径]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fileguard.integrity import write_manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="生成 MANIFEST.sha256（逐文件 sha256）")
    ap.add_argument("--root", default=".", help="项目根目录，默认当前目录")
    ap.add_argument("--out", default=None, help="清单路径，默认 <root>/MANIFEST.sha256")
    args = ap.parse_args()

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"目录不存在：{root}")
        return 2
    try:
        count, total, target, fingerprint = write_manifest(
            root, Path(args.out).expanduser() if args.out else None)
    except ValueError as exc:
        print(exc)
        return 2

    print(f"已登记 {count} 个文件，合计 {total / 1024:.1f} KB")
    print(f"清单：{target}")
    print(f"清单指纹（可口头念前 8 位）：{fingerprint}")

    # 缓存目录会被完整性检查豁免，所以这里必须显式提一句：压包前清掉
    stale = sorted({p.name for p in root.rglob("*")
                    if p.is_dir() and p.name in {".ruff_cache", ".mypy_cache",
                                                 ".pytest_cache", "__pycache__"}})
    if stale:
        print(f"\n提醒：目录里有缓存（{'、'.join(stale)}），压包前请清掉——"
              "它们被清单豁免，会被悄悄带进压缩包。")
    print("\n把「清单指纹」和文件**分开**发给对方：同一条消息发出去，一起被换掉也能自洽。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
