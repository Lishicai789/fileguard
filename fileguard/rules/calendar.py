"""日历与名片（A 档）：.ics / .vcf。

两者都是纯文本，但带醒目的 BEGIN: 段标记，判起来干净利落。
"""

from __future__ import annotations

from fileguard.sniff import Format, Probe, register

FAMILY = "document"

ICS = Format(key="ics", label="iCalendar 日历", exts=("ics", "ifb", "ical"),
             mimes=("text/calendar",), family=FAMILY)
VCF = Format(key="vcf", label="vCard 名片", exts=("vcf", "vcard"),
             mimes=("text/vcard",), family=FAMILY)


def _mk(marker: str, fmt: Format):
    def probe(p: Probe) -> float:
        text = p.text_head(2048)
        if marker not in text:
            return 0.0
        return 1.0 if p.ext in fmt.exts else 0.85
    return probe


register(ICS, _mk("BEGIN:VCALENDAR", ICS), priority=9)
register(VCF, _mk("BEGIN:VCARD", VCF), priority=9)
