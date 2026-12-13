"""文档格式规则：PDF、旧版 Office（OLE2）、新版 Office（ZIP 套壳）、RTF、EPUB。

关键点：docx 和 zip 的签名完全相同，只能靠"壳里有没有 word/document.xml"分辨。
所以这里的判定不是看头几个字节，而是往里翻一眼。
"""

from __future__ import annotations

from .. import ole, ziprobe
from ..sniff import Format, Probe, register

FAMILY = "document"


def _f(key, label, exts, mimes=(), canonical=None, loose=()) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes, family=FAMILY,
                  canonical=canonical, loose=loose)


PDF = _f("pdf", "PDF 文档", ("pdf",), ("application/pdf",))
RTF = _f("rtf", "RTF 富文本文档", ("rtf",), ("application/rtf",))

# 旧版 Office：同一张 OLE2 脸，靠内部流名分辨
# loose：WPS 三件套与 Word/Excel/PPT 二进制完全同构，认它、但不催人改名
DOC = _f("doc", "Word 97-2003 文档", ("doc", "dot"), ("application/msword",),
         loose=("wps", "wpt"))
XLS = _f("xls", "Excel 97-2003 工作簿", ("xls", "xlt"), ("application/vnd.ms-excel",),
         loose=("et", "ett"))
PPT = _f("ppt", "PowerPoint 97-2003 演示文稿", ("ppt", "pps", "pot"),
         ("application/vnd.ms-powerpoint",), loose=("dps", "dpt"))
MSG = _f("msg", "Outlook 邮件", ("msg",), ("application/vnd.ms-outlook",), loose=("oft",))
OLE2 = _f("ole2", "OLE2 复合文档（旧版 Office 容器）",
          ("doc", "dot", "xls", "xlt", "ppt", "pps", "pot", "msg", "vsd", "msi"),
          loose=("wps", "wpt", "et", "ett", "dps", "dpt", "mpp", "pub", "oft"))

# 新版 Office：ZIP 套壳，靠内部标志文件分辨
DOCX = _f("docx", "Word 文档（docx）", ("docx", "docm", "dotx", "dotm"),
          ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",))
PPTX = _f("pptx", "PowerPoint 演示文稿（pptx）", ("pptx", "pptm", "ppsx", "potx"),
          ("application/vnd.openxmlformats-officedocument.presentationml.presentation",))
ODT = _f("odt", "OpenDocument 文本文档", ("odt", "ott", "fodt"), ("application/vnd.oasis.opendocument.text",))
ODP = _f("odp", "OpenDocument 演示文稿", ("odp", "otp"), ("application/vnd.oasis.opendocument.presentation",))
EPUB = _f("epub", "EPUB 电子书", ("epub",), ("application/epub+zip",))
ZIP = _f("zip", "ZIP 压缩包", ("zip",), ("application/zip",))


def _pdf(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"%PDF-") else 0.0


def _rtf(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"{\\rtf") else 0.0


# ---- OLE2 系 -------------------------------------------------------------
def _ole_names(p: Probe) -> tuple[str, ...]:
    try:
        return ole.stream_names(p.path)
    except (ole.OleError, OSError):
        return ()


def _ole_lookup(markers: tuple[str, ...]) -> float:
    def probe(p: Probe) -> float:
        if not ole.is_ole(p.head):
            return 0.0
        names = _ole_names(p)
        if not names:
            return 0.0
        return 0.95 if any(m in names for m in markers) else 0.0
    return probe


_doc = _ole_lookup(("WordDocument",))
_xls = _ole_lookup(("Workbook", "Book"))
_ppt = _ole_lookup(("PowerPoint Document",))
_msg = _ole_lookup(("__nameid_version1.0",))


def _ole2(p: Probe) -> float:
    """兜底：是 OLE2 但认不出具体是哪种。"""
    if not ole.is_ole(p.head):
        return 0.0
    return 0.6


# ---- ZIP 套壳系 ----------------------------------------------------------
def _zip_names(p: Probe) -> frozenset[str]:
    return ziprobe.names(p.path) or frozenset()


def _has(prefixes: tuple[str, ...], score: float = 0.98, exclude: tuple[str, ...] = ()):
    def probe(p: Probe) -> float:
        names = _zip_names(p)
        if not names:
            return 0.0
        if any(h in names for h in exclude):
            return 0.0
        return score if any(n.startswith(x) for x in prefixes for n in names) else 0.0
    return probe


_docx = _has(("word/document.xml",))
_pptx = _has(("ppt/presentation.xml",))


def _mimetype(p: Probe, expect: str) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    raw = ziprobe.read_small(p.path, "mimetype", 200)
    if not raw:
        return 0.0
    return 1.0 if raw.strip().decode("ascii", errors="ignore") == expect else 0.0


def _odt(p: Probe) -> float:
    return _mimetype(p, "application/vnd.oasis.opendocument.text")


def _odp(p: Probe) -> float:
    return _mimetype(p, "application/vnd.oasis.opendocument.presentation")


def _epub(p: Probe) -> float:
    return _mimetype(p, "application/epub+zip")


def _zip(p: Probe) -> float:
    """通用 ZIP：得先确认里面的标志文件都不在，否则应该由更具体的规则胜出。"""
    names = _zip_names(p)
    if not names:
        return 0.0
    if any(n.startswith(("word/document.xml", "xl/workbook", "ppt/presentation.xml")) for n in names):
        return 0.0
    return 0.6


register(PDF, _pdf, priority=10)
register(RTF, _rtf, priority=10)

register(DOCX, _docx, priority=12)
register(PPTX, _pptx, priority=12)
register(ODT, _odt, priority=12)
register(ODP, _odp, priority=12)
register(EPUB, _epub, priority=12)

register(DOC, _doc, priority=11)
register(MSG, _msg, priority=11)
register(PPT, _ppt, priority=11)
register(XLS, _xls, priority=11)
register(OLE2, _ole2, priority=1)

register(ZIP, _zip, priority=1)
