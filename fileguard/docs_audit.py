"""文档对账：文档里写的数字，必须等于代码里的事实。

为什么要有它：这一版里"代码走了、文档站着"发生过三次（规则数、自检项数、文件数）。
人眼对数字最不敏感，而数字错了比错别字更伤人——读者会照着它去数，然后发现对不上。

它不是通用文档检查器，只认几件具体的事：
    · README / 介绍页里出现的"格式数 / 探测器数 / 扩展名数 / 文件数 / 自检项数"
      必须等于实测值（不是"出现过"，是"每一个出现都等于"）；
    · README / 介绍页里不许出现已删除的概念（可选扩展包、packs、CC BY 这类历史残留）；
    · 历史报告（本次处理结果.txt）允许保留旧数字，但它末尾的「现况」一段必须是新的。

退出码：0 一致 / 1 有出入 / 2 文档读不到。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# 只在"面向读者"的文档上做严格检查；历史留档单独对待
STRICT_DOCS = ("README.md", "项目介绍.html")
HISTORY_DOC = "本次处理结果.txt"

# 已经删掉的概念，不许再出现在读者文档里
STALE_WORDS = ("可选扩展包", "大生态", "packs", "packs enable", "CC BY", "creativecommons")

# (正则, 实测值键, 人话名字)
NUMBER_PATTERNS = (
    (r"(\d+) 个格式", "rules", "格式数"),
    (r"(\d+) 条探测器", "probes", "探测器数"),
    (r"(\d+) 个扩展名", "exts", "扩展名数"),
    (r"(\d+) 个文件一致", "files", "文件数"),
)

# 自检项数在两处各出现一次，都得对（HTML 已去掉标签，所以按纯文本匹配）
CHECK_PATTERNS = (
    (r"(\d+) 项开机自检", "介绍页徽章"),
    (r"结论：全部通过（(\d+)/\d+）", "自检结论"),
)


def _plain(text: str) -> str:
    """把 HTML 标签去掉再比数字。

    否则 `<b>291</b><span>个扩展名</span>` 这种排版会让 "291 个扩展名" 永远匹配不上，
    检查器就会误报"没找到表述"——那比不查还烦。
    """
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S)
    # 标签换成空格再归一空白：否则 "291</b><span>个扩展名" 会粘成 "291个扩展名"
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))


@dataclass
class Live:
    rules: int
    probes: int
    exts: int
    files: int


@dataclass
class Report:
    live: Live
    checks: int | None = None
    issues: list[str] = field(default_factory=list)
    checked: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def code(self) -> int:
        return 0 if self.ok else 1


def measure(root: Path) -> Live:
    """从代码里取事实，不读任何文档。"""
    from . import integrity, sniff

    sniff.load_rules()
    formats = sniff.formats()
    exts: set[str] = set()
    for f in formats:
        exts.update(f.exts)
        exts.update(f.loose)
    return Live(rules=len(formats), probes=len(sniff._ENTRIES),
                exts=len(exts), files=len(integrity.collect_files(root)))


def _block_issues(text: str) -> list[str]:
    """代码块里的两类残渣：

    1. 同一条命令出现两次、注释却不同 —— 通常是改期望值时只改了一处，
       读者会不知道该信哪份（"30 正常"和"44 正常"并存这种）。
    2. 自检示例里「结论（N/N）」与真正列出的编号行数不符 —— 加了新检查
       却没把示例补全，读者会以为少跑了几项。
    """
    issues: list[str] = []
    for block_no, block in enumerate(re.findall(r"```[^\n]*\n(.*?)```", text, flags=re.S), 1):
        lines = block.splitlines()

        # 1) 同一命令、不同注释
        by_cmd: dict[str, set[str]] = {}
        for line in lines:
            raw = line.strip()
            if len(raw) < 8:
                continue
            cmd, _, comment = raw.partition("#")
            cmd = " ".join(cmd.split())
            if cmd and comment.strip():
                by_cmd.setdefault(cmd, set()).add(comment.strip())
        for cmd, comments in by_cmd.items():
            if len(comments) > 1:
                issues.append(f"代码块 {block_no}：同一命令有两种不同期望/说明（{cmd[:40]}…）")

        # 2) 自检示例：结论 N/N 与列出的编号行数
        joined = "\n".join(lines)
        m = re.search(r"结论：全部通过（(\d+)/(\d+)）", joined)
        if m:
            numbered = len([ln for ln in lines if re.match(r"^\s*\d+\.\s", ln)])
            if numbered != int(m.group(1)):
                issues.append(f"代码块 {block_no}：结论写 {m.group(1)}/{m.group(2)}，"
                              f"实际只列了 {numbered} 项")
    return issues


def audit(root: Path, checks: int | None = None) -> Report:
    root = Path(root)
    rep = Report(live=measure(root), checks=checks)
    values = {"rules": rep.live.rules, "probes": rep.live.probes,
              "exts": rep.live.exts, "files": rep.live.files}

    for name in STRICT_DOCS:
        path = root / name
        if not path.exists():
            rep.issues.append(f"{name}：文件不存在")
            continue
        raw = path.read_text(encoding="utf-8")
        text = _plain(raw)
        rep.checked.append(name)

        for pattern, key, label in NUMBER_PATTERNS:
            found = [int(v) for v in re.findall(pattern, text)]
            if not found:
                rep.issues.append(f"{name}：没找到「{label}」的表述")
                continue
            wrong = sorted({v for v in found if v != values[key]})
            if wrong:
                rep.issues.append(
                    f"{name}：{label}写成了 {'/'.join(map(str, wrong))}，实际是 {values[key]}")

        if checks is not None:
            for pattern, where in CHECK_PATTERNS:
                found = [int(v) for v in re.findall(pattern, text)]
                if found and any(v != checks for v in found):
                    rep.issues.append(
                        f"{name}（{where}）：自检项数写成 {'/'.join(map(str, found))}，实际是 {checks}")

        for dup in _block_issues(raw):   # 结构检查必须用原文（压平会吃掉换行）
            rep.issues.append(f"{name}：{dup}")

        for word in STALE_WORDS:
            if word in raw:
                rep.issues.append(f"{name}：还残留已删除的说法「{word}」")

    # 历史报告：允许旧数字，但「现况」一段必须是新的
    history = root / HISTORY_DOC
    if history.exists():
        rep.checked.append(HISTORY_DOC)
        tail = history.read_text(encoding="utf-8")
        if "现况" not in tail:
            rep.issues.append(f"{HISTORY_DOC}：缺少「现况」段落，读者会以为内容还是旧的")
        else:
            block = tail[tail.rindex("现况"):]
            for label, value in (("文件", rep.live.files), ("格式", rep.live.rules),
                                 ("探测器", rep.live.probes), ("扩展名", rep.live.exts)):
                if str(value) not in block:
                    rep.issues.append(f"{HISTORY_DOC}：现况段里没写「{label} {value}」")

    return rep


def render(rep: Report) -> str:
    lines = ["文档对账"]
    lines.append("=" * 46)
    lines.append(f"实测：{rep.live.rules} 个格式 / {rep.live.probes} 条探测器 / "
                 f"{rep.live.exts} 个扩展名 / {rep.live.files} 个文件"
                 + (f" / {rep.checks} 项自检" if rep.checks else ""))
    lines.append(f"对账：{'、'.join(rep.checked)}")
    if rep.ok:
        lines.append("\n✓ 三份文档的数字与代码一致。")
    else:
        lines.append(f"\n✗ {len(rep.issues)} 处不一致：")
        for issue in rep.issues:
            lines.append(f"  · {issue}")
        lines.append("\n处置：改文档，别改数字——数字是代码说的，不是文档说的。")
    return "\n".join(lines)
