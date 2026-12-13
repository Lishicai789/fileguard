"""表格格式规则：xlsx / xlsb / ods / csv / tsv。

CSV 是"没穿马甲的表格"——纯文本里的表格，只能靠分隔符结构嗅出来。
这条规则最大的价值是抓出那些"其实是 CSV，却被存成 .xls / .png"的文件。

注意：判定必须够严，否则一篇逗号很多的 Markdown 会被误判成 CSV（真踩过）。
"""

from __future__ import annotations

from .. import ziprobe
from ..sniff import Format, Probe, looks_like_text, register

FAMILY = "sheet"

_CODE_HEADS = ("#", "<", "{", "[", "!", "//", "/*", "*", "-", ">", "`", "%", "@")


def _f(key, label, exts, mimes=(), canonical=None, loose=()) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes, family=FAMILY,
                  canonical=canonical, loose=loose)


XLSX = _f("xlsx", "Excel 工作簿（xlsx）", ("xlsx", "xlsm", "xltx", "xltm"),
          ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",))
XLSB = _f("xlsb", "Excel 二进制工作簿（xlsb）", ("xlsb",),
          ("application/vnd.ms-excel.sheet.binary.macroEnabled.12",))
ODS = _f("ods", "OpenDocument 电子表格", ("ods", "ots", "fods"),
         ("application/vnd.oasis.opendocument.spreadsheet",))
CSV = _f("csv", "CSV 表格（纯文本）", ("csv",), ("text/csv",), canonical="csv")
TSV = _f("tsv", "TSV 表格（制表符分隔）", ("tsv",), ("text/tab-separated-values",), canonical="tsv")


def _names(p: Probe) -> frozenset[str]:
    return ziprobe.names(p.path) or frozenset()


def _xlsx(p: Probe) -> float:
    names = _names(p)
    return 0.98 if names and "xl/workbook.xml" in names else 0.0


def _xlsb(p: Probe) -> float:
    names = _names(p)
    return 0.98 if names and "xl/workbook.bin" in names else 0.0


def _ods(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    raw = ziprobe.read_small(p.path, "mimetype", 200)
    return 1.0 if raw.strip().decode("ascii", errors="ignore") == "application/vnd.oasis.opendocument.spreadsheet" else 0.0


def _columns(head: bytes, strict: bool) -> int:
    """返回稳定的列数（0 表示不像表格）。"""
    if not looks_like_text(head):
        return 0
    text = head.decode("utf-8", errors="ignore") or head.decode("gb18030", errors="ignore")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()][:40]
    if len(lines) < (3 if strict else 2):
        return 0
    if strict:
        if lines[0].startswith(_CODE_HEADS):
            return 0
        # 代码/散文里逗号分布散乱，表格则高度整齐
        if (len({ln.count(",") for ln in lines}) > 1
                and len({ln.count(";") for ln in lines}) > 1
                and len({ln.count("\t") for ln in lines}) > 1):
            return 0

    best = 0
    for delim in (",", ";", "\t"):
        counts = [ln.count(delim) for ln in lines]
        if min(counts) < 1:
            continue
        spread = max(counts) - min(counts)
        if spread > (0 if strict else max(1, min(counts) * 0.5)):
            continue
        best = max(best, min(counts) + 1)
    return best


def _csv(p: Probe) -> float:
    return 1.0 if p.ext == "csv" and _columns(p.head, strict=False) else 0.0


def _tsv(p: Probe) -> float:
    return 1.0 if p.ext == "tsv" and _columns(p.head, strict=False) else 0.0


def _tabular_any(p: Probe) -> float:
    """扩展名不是表格、内容却是规整表格：给 0.9，让真正带签名的格式优先。"""
    if p.ext in ("csv", "tsv"):
        return 0.0
    return 0.9 if _columns(p.head, strict=True) else 0.0


register(XLSX, _xlsx, priority=12)
register(XLSB, _xlsb, priority=12)
register(ODS, _ods, priority=12)
register(CSV, _csv, priority=5)
register(TSV, _tsv, priority=5)
register(CSV, _tabular_any, priority=4)
