"""办公周边（A 档）：Microsoft Works·WPS、Access、Visio、OneNote、XPS。

难点在于"同一个容器里住着不同房客"：
- .wps / .et / .dps 与 .doc / .xls / .ppt 共用 CFB 容器，只能看内部流名；
- 若流名对不上，还有可能是 Microsoft Works 的老文档（CONTENTS / MN0 流）；
- .xps 是 ZIP 套壳，看 FixedDocSeq.fdseq；
- OneNote 有稳定的 GUID 头，算是难得的好消息。
"""

from __future__ import annotations

from fileguard import ole, ziprobe
from fileguard.sniff import Format, Probe, register

FAMILY = "document"


def _f(key, label, exts, mimes=(), canonical=None, loose=()) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes,
                  family=FAMILY, canonical=canonical, loose=loose)


WORKS = _f("works", "Microsoft Works 文档（老 .wps）", ("wps", "wpt"))
PUB = _f("pub", "Microsoft Publisher 出版物（pub）", ("pub", "pubx"))
MDB = _f("mdb", "Access 数据库（mdb）", ("mdb",))
ACCDB = _f("accdb", "Access 数据库（accdb）", ("accdb",))
MPP = _f("mpp", "Microsoft Project 项目计划（mpp）", ("mpp", "mpt"), canonical="mpp")
VSD = _f("vsd", "Visio 绘图（vsd）", ("vsd", "vss", "vst"))
VSDX = _f("vsdx", "Visio 绘图（vsdx）", ("vsdx", "vssx", "vstx"))
ONE = _f("one", "OneNote 笔记本", ("one", "onetoc2"))
XPS = _f("xps", "XPS 固定版式文档", ("xps", "oxps"))


def _names(p: Probe) -> tuple[str, ...]:
    try:
        return ole.stream_names(p.path)
    except (ole.OleError, OSError):
        return ()


def _works(p: Probe) -> float:
    """Microsoft Works：CONTENTS（含 CHNKWKS/CHNKINK）或老版的 MN0 流。

    注意：Publisher 里也有一个 CONTENTS 流，误判过一次（会被建议改名成 .wps），
    所以先用 Quill+Escher 把 Publisher 排除掉。
    """
    if not ole.is_ole(p.head):
        return 0.0
    names = set(_names(p))
    if not names:
        return 0.0
    if {"Quill", "Escher"} <= names:
        return 0.0
    return 0.9 if ("CONTENTS" in names or "MN0" in names) else 0.0


def _pub(p: Probe) -> float:
    """Publisher 的指纹（用 Apache Tika 的 testPUBLISHER.pub 验出来的）：
    Quill / QuillSub 是文本与样式，Escher / EscherStm 是图形，Objects 是嵌入对象。
    两者同时出现基本就锁定了。"""
    if not ole.is_ole(p.head):
        return 0.0
    names = set(_names(p))
    if not names:
        return 0.0
    if {"Quill", "Escher"} <= names:
        return 0.98
    if "QuillSub" in names or "EscherStm" in names:
        return 0.8
    return 0.0


def _access(kind: bytes) -> float:
    """Access 头：00 01 00 00 之后紧跟产品串。切片长度必须跟着串长走，
    多算一个字节就永远匹配不上（曾经把 .mdb 认成 TrueType 字体的元凶）。"""
    def probe(p: Probe) -> float:
        if p.head[0:4] != b"\x00\x01\x00\x00":
            return 0.0
        return 1.0 if p.head[4:4 + len(kind)] == kind else 0.0
    return probe


_mdb = _access(b"Standard Jet DB")
_accdb = _access(b"Standard ACE DB")


def _vsd(p: Probe) -> float:
    if not ole.is_ole(p.head):
        return 0.0
    return 0.95 if "VisioDocument" in _names(p) else 0.0


def _vsdx(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    names = ziprobe.names(p.path) or frozenset()
    return 0.95 if "visio/document.xml" in names else 0.0


def _mpp(p: Probe) -> float:
    """Project 的指纹在内部流名上（用一个 392KB 的真实 .mpp 验出来的）：
    TBknd* 一族的表流最独特，老版本可能没有 TBknd，但一定同时有
    Var2Data / Props / CFilter 这套组合。"""
    if not ole.is_ole(p.head):
        return 0.0
    names = set(_names(p))
    if not names:
        return 0.0
    if any(n.startswith("TBknd") for n in names):
        return 0.98
    if {"Var2Data", "Props"} <= names and names & {"CFilter", "CTable", "CV_iew"}:
        return 0.85
    return 0.0


_ONE_GUID = bytes.fromhex("e4525c7b8cd8a74daeb15378d02996d3")


def _one(p: Probe) -> float:
    return 1.0 if p.head.startswith(_ONE_GUID) else 0.0


def _xps(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    names = ziprobe.names(p.path) or frozenset()
    hit = {"FixedDocSeq.fdseq", "FixedDocumentSequence.fdseq"} & set(names)
    return 0.95 if hit else 0.0


register(WORKS, _works, priority=14)
register(PUB, _pub, priority=16)          # 必须压过 Works 的 CONTENTS 判据
register(MDB, _mdb, priority=12)
register(ACCDB, _accdb, priority=12)
register(MPP, _mpp, priority=15)
register(VSD, _vsd, priority=13)
register(VSDX, _vsdx, priority=13)
register(ONE, _one, priority=12)
register(XPS, _xps, priority=12)
