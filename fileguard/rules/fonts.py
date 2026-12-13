"""字体文件（B 档）：ttf / otf / ttc / woff / woff2 / eot。

字体是"签名最老实"的一类：四个字节就把身份交代得明明白白。
唯一的例外是 EOT（IE 时代的嵌入式字体），只能靠版本字段与扩展名联合判断。
"""

from __future__ import annotations

from fileguard.sniff import Format, Probe, register

FAMILY = "font"


def _f(key, label, exts, mimes=(), canonical=None) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes,
                  family=FAMILY, canonical=canonical)


TTF = _f("ttf", "TrueType 字体", ("ttf",), ("font/ttf",))
OTF = _f("otf", "OpenType 字体", ("otf",), ("font/otf",))
TTC = _f("ttc", "字体集合（ttc）", ("ttc", "otc"), ("font/collection",), canonical="ttc")
WOFF = _f("woff", "WOFF 网页字体", ("woff",), ("font/woff",))
WOFF2 = _f("woff2", "WOFF2 网页字体", ("woff2",), ("font/woff2",))
EOT = _f("eot", "EOT 网页字体（IE 时代）", ("eot",), ("application/vnd.ms-fontobject",))


def _ttf(p: Probe) -> float:
    return 1.0 if p.head.startswith((b"\x00\x01\x00\x00", b"\x00\x02\x00\x00", b"true")) else 0.0


def _otf(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"OTTO") else 0.0


def _ttc(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"ttcf") else 0.0


def _woff(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"wOFF") else 0.0


def _woff2(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"wOF2") else 0.0


_EOT_VERSIONS = (b"\x01\x00\x02\x00", b"\x02\x00\x01\x00", b"\x00\x00\x01\x00")


def _eot(p: Probe) -> float:
    """EOT 头前 4 字节是文件长度，8~12 是版本号，组合起来够用。"""
    if p.size < 64 or p.ext != "eot":
        return 0.0
    declared = int.from_bytes(p.head[0:4], "little")
    if declared and abs(declared - p.size) > 16:
        return 0.0
    return 0.9 if p.head[8:12] in _EOT_VERSIONS else 0.6


register(TTF, _ttf, priority=11)
register(OTF, _otf, priority=11)
register(TTC, _ttc, priority=12)
register(WOFF, _woff, priority=11)
register(WOFF2, _woff2, priority=11)
register(EOT, _eot, priority=2)
