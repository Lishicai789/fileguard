"""打发布包：collect_files 一份口径 → 清单 → zip，三者同源。

为什么自己写：外部打包器会把 .command / .bat 误判成高危后缀、把 tools/ 当成"随包工具"，
甚至静默跳过 macOS 启动器还报成功。这个脚本只做三件事，且都基于同一份文件清单：

    1. 用 fileguard.integrity.collect_files() 决定"哪些文件进包"——与 verify 用的是同一份逻辑
    2. 顺手重写 MANIFEST.sha256 并打印指纹
    3. 打成 zip（顶层一个目录，解压不会散落一地）

用法：
    python tools/make_zip.py                 # 输出到 dist/fileguard-<版本>.zip
    python tools/make_zip.py --out 别的.zip
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fileguard import integrity  # noqa: E402

VERSION = "0.9"
EXCLUDE_SUFFIX = {".pub", ".mpp"}          # 第三方样本不进包（见 .gitignore）


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="打发布包（清单与压缩包同源）")
    ap.add_argument("--out", default=None, help="输出 zip 路径")
    args = ap.parse_args(argv)

    # 1) 清单：与校验端共用同一份收集逻辑
    count, total, manifest, fingerprint = integrity.write_manifest(ROOT)
    rows = integrity.collect_files(ROOT)

    # 2) 顺手确认第三方样本没混进来（它们被 .gitignore 排除，也该被 zip 排除）
    leaked = [rel for rel, _ in rows if (ROOT / rel).suffix in EXCLUDE_SUFFIX]
    if leaked:
        print("✗ 第三方样本混进了清单：" + "、".join(leaked[:3]))
        return 2

    # 3) 打包
    out = Path(args.out).expanduser() if args.out else ROOT / "dist" / f"fileguard-{VERSION}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    top = f"fileguard-{VERSION}"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, _ in rows:
            zf.write(ROOT / rel, f"{top}/{rel}")
        # 清单本身要进包：collect_files 把它排除了（它不能给自己算哈希），
        # 但收件人正是靠它来验的——少了它，前一步全白做。
        zf.write(manifest, f"{top}/{integrity.MANIFEST_NAME}")

    # 4) 包外清单（走另一条渠道发给对方，用于交叉核对）
    side = out.with_suffix(".MANIFEST.sha256")
    side.write_text(manifest.read_text(encoding="utf-8"), encoding="utf-8")

    zip_hash = hashlib.sha256(out.read_bytes()).hexdigest()
    print(f"已打包：{out}")
    print(f"  文件数：{count}　原始大小：{total / 1024:.1f} KB　"
          f"包大小：{out.stat().st_size / 1024:.1f} KB")
    print(f"  清单指纹：{fingerprint}")
    print(f"  包指纹　：{zip_hash[:16]}…")
    print(f"  包外清单：{side.name}（和 zip 分两条渠道发）")
    print(f"\n对方解压后：cd {top} && python -m fileguard verify")
    return 0


if __name__ == "__main__":
    sys.exit(main())
