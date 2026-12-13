"""【样板】新增一个格式家族，只需要抄这个文件。

1. 复制本文件为 rules/media.py（或 documents.py / archives.py ...）
2. 改 Format 的 key/label/exts，
3. 写一个返回 0~1 的 detect 函数，
4. register(...) 挂牌。
主程序、命令行、报告格式全部不用动，重启即生效。

例如：让 PDF 走上审判席
--------------------------------------------------------------------------
from ..sniff import Format, Probe, register

PDF = Format(
    key="pdf",
    label="PDF 文档",
    exts=("pdf",),
    mimes=("application/pdf",),
    family="document",
)

register(PDF, lambda p: 1.0 if p.startswith(b"%PDF-") else 0.0, priority=10)
--------------------------------------------------------------------------
"""

from ..sniff import Format, Probe

DEMO = Format(
    key="demo-never-loads",
    label="不会被加载的样板格式",
    exts=("demo",),
    family="sample",
)


def _demo(p: Probe) -> float:
    return 0.0
