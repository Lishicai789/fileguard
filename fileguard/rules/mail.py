"""邮件类（A 档）：Outlook 数据文件、标准 .eml。

.eml 没有魔数，只能看 RFC822 头。好在头字段组合很有辨识度：
From / To / Subject 三条同时在，基本就是邮件。
"""

from __future__ import annotations

from fileguard.sniff import Format, Probe, register

FAMILY = "document"

PST = Format(key="pst", label="Outlook 数据文件（pst/ost）", exts=("pst", "ost"),
             mimes=("application/vnd.ms-outlook",), family=FAMILY, canonical="pst")
EML = Format(key="eml", label="电子邮件（eml）", exts=("eml", "emlx"),
             mimes=("message/rfc822",), family=FAMILY)

_HEADERS = (b"return-path:", b"received:", b"delivered-to:", b"mime-version:", b"message-id:")


def _pst(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"!BDN") else 0.0


def _eml(p: Probe) -> float:
    low = p.head[:2048].lower()
    if b"from:" not in low:
        return 0.0
    if not (b"subject:" in low or b"to:" in low):
        return 0.0
    hits = sum(1 for h in _HEADERS if h in low)
    if hits < 1 and p.ext not in EML.exts:
        return 0.0
    score = 0.78 + min(0.22, hits * 0.05)
    return round(score, 2) if p.ext in EML.exts else (0.85 if hits >= 2 else 0.0)


register(PST, _pst, priority=12)
register(EML, _eml, priority=8)
