"""电子书与离线文档（A 档）：mobi/azw3、fb2、cbz、djvu、chm。

几种格式的签名都很干脆，唯独 .cbz 是「ZIP 里装了一堆图」，
靠"图片条目占比"来判断——这也是漫画包的行业惯例。
"""

from __future__ import annotations

from fileguard import ziprobe
from fileguard.sniff import Format, Probe, register

FAMILY = "document"

MOBI = Format(key="mobi", label="Kindle 电子书（mobi/azw3）",
              exts=("mobi", "azw", "azw3", "prc"), family=FAMILY, canonical="mobi")
FB2 = Format(key="fb2", label="FictionBook 电子书", exts=("fb2",), family=FAMILY)
CBZ = Format(key="cbz", label="漫画/图册包（cbz）", exts=("cbz",), family=FAMILY)
DJVU = Format(key="djvu", label="DjVu 扫描文档", exts=("djvu", "djv"), family=FAMILY, canonical="djvu")
CHM = Format(key="chm", label="CHM 帮助文档", exts=("chm",), family=FAMILY)

_IMG = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif")


def _mobi(p: Probe) -> float:
    # PalmDB 头 60 字节处是类型标识
    kind = p.head[60:68]
    return 1.0 if kind in (b"BOOKMOBI", b"TEXtREAd") else 0.0


def _fb2(p: Probe) -> float:
    text = p.text_head(2048)
    return 0.95 if "<FictionBook" in text else 0.0


def _cbz(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    names = ziprobe.names(p.path) or frozenset()
    if not names:
        return 0.0
    # 里面混着 Office 标志就不是漫画包
    if any(n.startswith(("word/", "xl/", "ppt/")) for n in names):
        return 0.0
    files = [n for n in names if not n.endswith("/")]
    if not files:
        return 0.0
    imgs = sum(1 for n in files if n.lower().endswith(_IMG))
    return 0.9 if imgs / len(files) >= 0.6 else 0.0


def _djvu(p: Probe) -> float:
    if not p.head.startswith(b"AT&TFORM"):
        return 0.0
    return 1.0 if p.head[12:16] in (b"DJVU", b"DJVM", b"DJVI", b"THUM") else 0.8


def _chm(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"ITSF") else 0.0


register(MOBI, _mobi, priority=12)
register(FB2, _fb2, priority=12)
register(CBZ, _cbz, priority=12)
register(DJVU, _djvu, priority=12)
register(CHM, _chm, priority=12)
