"""设计与笔记类（B 档）：ai / ps·eps / indd / sketch / xmind / enex。

最值得说的是 .ai：现代 Illustrator 文件本质就是**改了名的 PDF**，
老文件则是 PostScript。所以 AI 规则必须比 PDF 规则优先级更高，
否则每张 .ai 都会被劝着改成 .pdf——那才是帮倒忙。
"""

from __future__ import annotations

from fileguard import ziprobe
from fileguard.sniff import Format, Probe, register

DESIGN = "design"
DOC = "document"

AI = Format(key="ai", label="Adobe Illustrator 图形", exts=("ai",),
            mimes=("application/postscript",), family=DESIGN)
POSTSCRIPT = Format(key="postscript", label="PostScript 文档（ps/eps）",
                    exts=("ps", "eps", "epsi", "epsf"),
                    mimes=("application/postscript",), family=DESIGN, canonical="ps")
INDD = Format(key="indd", label="InDesign 排版文档", exts=("indd", "indt"),
              family=DESIGN, canonical="indd")
SKETCH = Format(key="sketch", label="Sketch 设计稿", exts=("sketch",), family=DESIGN)
XMIND = Format(key="xmind", label="XMind 思维导图", exts=("xmind",), family=DOC)
ENEX = Format(key="enex", label="Evernote 导出包", exts=("enex",), family=DOC)

_INDD_MAGIC = bytes.fromhex("0606edf5d81d46e5bd31efe7fe74b71dca")


def _ai(p: Probe) -> float:
    """只有扩展名是 .ai 时才主张，避免把所有 PDF 都抢走。"""
    if p.ext not in AI.exts:
        return 0.0
    if p.head.startswith(b"%PDF-") or p.head.startswith(b"%!PS"):
        return 1.0
    return 0.0


def _postscript(p: Probe) -> float:
    if not p.head.startswith(b"%!PS"):
        return 0.0
    return 1.0 if p.ext in POSTSCRIPT.exts else 0.9


def _indd(p: Probe) -> float:
    return 1.0 if p.head.startswith(_INDD_MAGIC) else 0.0


def _sketch(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    names = ziprobe.names(p.path) or frozenset()
    return 0.95 if {"document.json", "meta.json"} <= set(names) else 0.0


def _xmind(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    names = ziprobe.names(p.path) or frozenset()
    return 0.95 if ({"content.json", "content.xml"} & set(names)) else 0.0


def _enex(p: Probe) -> float:
    text = p.text_head(1024)
    return 0.95 if "<en-export" in text else 0.0


register(AI, _ai, priority=15)          # 必须压过 PDF
register(POSTSCRIPT, _postscript, priority=13)
register(INDD, _indd, priority=13)
register(SKETCH, _sketch, priority=13)
register(XMIND, _xmind, priority=13)
register(ENEX, _enex, priority=13)
