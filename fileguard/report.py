"""输出：给人看的表格、给机器吃的 JSON / CSV。"""

from __future__ import annotations

import csv
import io
import json
import os
import unicodedata
from pathlib import Path

from .core import VERDICT_LABEL, Finding, to_dict

# 表格里的状态标签刻意用纯 ASCII+汉字：等宽终端里 emoji 宽度不可控，会把表格撑歪
MARKS = {
    "ok": "[OK]",
    "alias": "[OK]",
    "empty": "[--]",
    "noext": "[??]",
    "unknown": "[??]",
    "rename": "[!!]",
    "corrupt": "[XX]",
}


def human_size(n: int) -> str:
    if n < 1024:
        return f"{n}B"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1024.0
        if n < 1024:
            return f"{n:.1f}{unit}"
    return f"{n:.1f}PB"


def disp_width(s: str) -> int:
    w = 0
    for ch in s:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def truncate(s: str, width: int) -> str:
    if disp_width(s) <= width:
        return s
    out, w = "", 0
    for ch in s:
        cw = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if w + cw > width - 1:
            break
        out += ch
        w += cw
    return out + "…"


def pad(s: str, width: int, align: str = "left") -> str:
    gap = max(0, width - disp_width(s))
    if align == "right":
        return " " * gap + s
    return s + " " * gap


def _common_root(paths: list[Path]) -> Path | None:
    if not paths:
        return None
    try:
        return Path(os.path.commonpath([str(p.parent) for p in paths]))
    except ValueError:
        return None


def _rel(path: Path, root: Path | None) -> str:
    if root is None:
        return str(path)
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def render_table(findings: list[Finding], show_all: bool = True, root: Path | None = None) -> str:
    if not findings:
        return "没有扫描到任何文件。"
    root = root or _common_root([f.path for f in findings])
    rows = []
    for f in findings:
        status = f"{MARKS.get(f.verdict, '·')} {VERDICT_LABEL.get(f.verdict, f.verdict)}"
        if f.fmt:
            actual = f.fmt.label
        elif f.detail:
            actual = f.detail.replace("实为 ", "")
        else:
            actual = "—"
        declared = f".{f.ext}" if f.ext else "—"
        note = "；".join(f.hints) if f.hints else (f.detail if f.fmt else "")
        rows.append([status, actual, declared, human_size(f.size), _rel(f.path, root), note])

    headers = ["状态", "实际格式", "声明", "大小", "文件", "说明"]
    widths = [max(disp_width(h), *(disp_width(r[i]) for r in rows)) for i, h in enumerate(headers)]
    widths[0] = max(widths[0], 8)
    widths[1] = min(max(widths[1], 8), 30)
    widths[4] = min(widths[4], 60)
    widths[5] = min(widths[5], 60)

    out = []
    out.append("  ".join(pad(h, widths[i]) for i, h in enumerate(headers)).rstrip())
    out.append("  ".join("─" * widths[i] for i in range(len(headers))))
    for r in rows:
        cells = [truncate(r[i], widths[i]) for i in range(len(headers))]
        out.append("  ".join([pad(cells[0], widths[0]), pad(cells[1], widths[1]),
                              pad(cells[2], widths[2]), pad(cells[3], widths[3], "right"),
                              pad(cells[4], widths[4]), cells[5]]).rstrip())
    return "\n".join(out)


def render_summary(findings: list[Finding]) -> str:
    total = len(findings)
    if not total:
        return "共 0 个文件。"
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.verdict] = counts.get(f.verdict, 0) + 1
    parts = [f"{VERDICT_LABEL.get(k, k)} {v}" for k, v in
             sorted(counts.items(), key=lambda kv: -kv[1])]
    bad = sum(v for k, v in counts.items() if k in ("rename", "corrupt"))
    head = f"共检查 {total} 个文件 · " + " / ".join(parts)
    if bad:
        tail = f"\n⚠️  {bad} 个文件需要处理（其中 {counts.get('rename', 0)} 个扩展名与内容不符）"
    else:
        tail = "\n🎉 全部对得上，放心交给下游。"
    return head + tail


def to_json(findings: list[Finding]) -> str:
    payload = {
        "checked": len(findings),
        "mismatch": sum(1 for f in findings if f.verdict in ("rename", "corrupt")),
        "needs_fix": sum(1 for f in findings if f.needs_fix),
        "findings": [to_dict(f) for f in findings],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def to_csv(findings: list[Finding]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["路径", "声明扩展名", "实际格式", "置信度", "判定", "建议扩展名", "大小(字节)", "备注", "附加信息"])
    for f in findings:
        w.writerow([
            str(f.path), f.raw_suffix, f.fmt.key if f.fmt else "",
            round(f.confidence, 2), VERDICT_LABEL.get(f.verdict, f.verdict),
            f.target_ext, f.size, "；".join(f.hints), f.detail,
        ])
    return buf.getvalue()
