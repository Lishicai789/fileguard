"""生成一批"冒名顶替"样本，用来验证 fileguard 是否还能认出它们。

用法：
    python tests/make_samples.py            # 生成到 tests/_samples
    python -m fileguard scan tests/_samples --deep

每加一批新格式规则，就把新样例追加到 SAMPLES 里，跑一遍看是否仍全部命中。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent / "_samples"

# (生成的文件名, 真实内容, 期望判定)
CASES = [
    ("ok_png.png", "png", "ok"),
    ("lie_png_is_jpg.png", "jpg", "rename"),
    ("lie_jpg_is_png.jpg", "png", "rename"),
    ("lie_gif_is_png.png", "gif", "rename"),
    ("lie_webp_is_png.png", "webp", "rename"),
    ("lie_tiff_is_jpg.jpg", "tiff", "rename"),
    ("no_ext_file", "jpg", "noext"),
    ("alias.jpeg", "jpg", "ok"),
    ("text_is_png.png", "text", "rename"),
    ("empty.png", "empty", "empty"),
]


def build(root: Path = ROOT) -> Path:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)

    src = root / "_build"
    src.mkdir()
    Image.new("RGB", (64, 48), (200, 30, 30)).save(src / "png.png")
    Image.new("RGB", (64, 48), (30, 200, 30)).save(src / "jpg.jpg", quality=90)
    Image.new("RGB", (20, 20), (30, 30, 200)).save(src / "gif.gif")
    Image.new("RGB", (32, 32), (120, 120, 30)).save(src / "tiff.tiff")
    Image.new("RGB", (32, 32), (30, 120, 120)).save(src / "webp.webp")
    (src / "text.txt").write_text("这其实是一段文字，不是图。", encoding="utf-8")
    (src / "empty.txt").write_bytes(b"")

    source_file = {
        "png": "png.png", "jpg": "jpg.jpg", "gif": "gif.gif", "tiff": "tiff.tiff",
        "webp": "webp.webp", "text": "text.txt", "empty": "empty.txt",
    }
    for name, kind, _ in CASES:
        shutil.copy(src / source_file[kind], root / name)

    # 截断的 PNG：签名对、内容残，只有 --deep 能抓到
    data = (src / "png.png").read_bytes()
    (root / "truncated.png").write_bytes(data[:120])

    shutil.rmtree(src)
    return root


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    out = build(target)
    print(f"已生成 {len(list(out.iterdir()))} 个样本：{out}")
