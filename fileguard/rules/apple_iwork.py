"""苹果 iWork 三兄弟（A 档）：.pages / .numbers / .key。

同一个后缀横跨两代结构，所以这里只敢判「家族」，不硬猜具体是哪个 App：
- iWork '09：包里有 index.xml / index.apxl / index.numbers
- 2013 之后：正文拆进一堆 .iwa（Snappy 压缩的对象快照）

要细分是哪一款，得解 IWA 里的对象类型表——那是另一个工程，这里诚实地说"是 iWork"。
"""

from __future__ import annotations

from fileguard import ziprobe
from fileguard.sniff import Format, Probe, register

FAMILY = "document"

IWORK = Format(
    key="iwork",
    label="苹果 iWork 文档（Pages/Numbers/Keynote）",
    exts=("pages", "numbers", "key"),
    family=FAMILY,
)

LEGACY_INDEX = {"index.xml", "index.apxl", "index.numbers"}


def _iwork(p: Probe) -> float:
    if p.head[0:2] != b"PK":
        return 0.0
    names = ziprobe.names(p.path) or frozenset()
    if not names:
        return 0.0
    if LEGACY_INDEX & set(names):
        return 1.0
    if any(n.lower().endswith(".iwa") for n in names):
        return 0.9
    return 0.0


register(IWORK, _iwork, priority=13)
