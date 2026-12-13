"""写文本文件，永远是 LF。Windows 的 write_text 会把 \n 变成 \r\n。

为什么单独有个工具：这个坑今晚犯了三次。CRLF 一进仓库，
清单逐字节校验就红，而内容一个字都没错——查起来最费时间。
写文档/代码请用它：

    python tools/write_text_lf.py <文件>           # 把现有文件就地规范成 LF
    python tools/write_text_lf.py --all            # 全项目文本文件（跳过样本/缓存/第三方）
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fileguard import integrity  # noqa: E402

TEXT_SUFFIX = {".py", ".md", ".txt", ".html", ".json", ".yaml", ".sha256",
               ".bat", ".sh", ".command", ".tmpl"}


def to_lf(path: Path) -> bool:
    data = path.read_bytes()
    if b"\r\n" not in data:
        return False
    path.write_bytes(data.replace(b"\r\n", b"\n"))
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="把文本文件规范为 LF")
    ap.add_argument("files", nargs="*", help="文件路径")
    ap.add_argument("--all", action="store_true", help="全项目（按完整性清单的文件集合）")
    args = ap.parse_args()

    targets: list[Path] = [Path(f).expanduser() for f in args.files]
    if args.all:
        targets = [ROOT / rel for rel, _ in integrity.collect_files(ROOT)]
        targets = [p for p in targets
                   if p.suffix.lower() in TEXT_SUFFIX
                   or p.name in (".gitignore", ".gitattributes", "LICENSE")]

    changed = [str(p) for p in targets if p.is_file() and to_lf(p)]
    print(f"已规范 {len(changed)} / {len(targets)} 个文件为 LF")
    for c in changed:
        print("  ·", c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
