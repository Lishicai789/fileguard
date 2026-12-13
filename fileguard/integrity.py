"""完整性校验的内核：清单怎么算、怎么验。

三个入口共用这一份逻辑（这一点是血泪）：
  · python -m fileguard verify     ← agent 自己跑的门
  · verify_manifest.py             ← 给收件人双击/命令行
  · make_manifest.py               ← 作者发版前生成

为什么必须同源：上一版我把「哪些文件不算」在两个脚本里各写了一份，
结果清单刚生成就被自己的校验判成"被污染"。生成端与校验端口径漂移，
是这类工具最容易复发的一个 bug。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

MANIFEST_NAME = "MANIFEST.sha256"

# 缓存与工具生成物：谁跑过什么检查都不该影响"这是不是原版"的判断
SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode", "node_modules",
             ".ruff_cache", ".mypy_cache", ".pytest_cache",
             "dist"}          # 发布产物自己不能进清单，否则包会套包
SKIP_DIR_PREFIX = ("_samples",)      # tests/_samples* 是每次生成的
SKIP_SUFFIX = {".pyc", ".pyo", ".tmp"}
SKIP_NAMES = {MANIFEST_NAME, "改名流水.jsonl"}

# 第三方样本（Apache-2.0）不进清单：它们不入库（见 .gitignore），
# 若写进清单，别人 clone 下来没下载就会报"缺失"，等于用自己的规矩坑别人。
SKIP_THIRD_PARTY = ("tests/real/",)
THIRD_PARTY_SUFFIX = {".pub", ".mpp"}


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def collect_files(root: Path, extra_skip: tuple[Path, ...] = ()) -> list[tuple[str, int]]:
    """返回 [(相对路径(posix), 字节数)]，顺序稳定。

    extra_skip：额外排除的具体文件路径。用来排除"正在被使用的那份清单"——
    它可能叫任何名字（旧版本、副本），只按文件名排除会漏。
    """
    skip_paths = {p.resolve() for p in extra_skip}
    rows: list[tuple[str, int]] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.resolve() in skip_paths:
            continue
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS or part.startswith(SKIP_DIR_PREFIX) for part in rel.parts[:-1]):
            continue
        if p.suffix in SKIP_SUFFIX or p.name in SKIP_NAMES:
            continue
        posix = rel.as_posix()
        if p.suffix in THIRD_PARTY_SUFFIX and any(posix.startswith(k) for k in SKIP_THIRD_PARTY):
            continue
        rows.append((rel.as_posix(), p.stat().st_size))
    return rows


def write_manifest(root: Path, out: Path | None = None) -> tuple[int, int, Path, str]:
    """生成清单，返回 (文件数, 总字节, 清单路径, 清单指纹前12位)。"""
    rows = collect_files(root)
    if not rows:
        raise ValueError("没有可登记的文件")

    lines = ["# fileguard 完整性清单 · 逐行：sha256  相对路径",
             f"# 校验：python -m fileguard verify {root}", ""]
    total = 0
    for rel, size in rows:
        lines.append(f"{sha256_file(root / rel)}  {rel}")
        total += size

    target = out or (root / MANIFEST_NAME)
    # 写字节而不是 write_text：Windows 上文本模式会把 \n 翻成 \r\n，
    # 同一份清单在 Win / Linux 上字节不同 → 指纹与"仓库=磁盘"的校验全废。
    target.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    fingerprint = hashlib.sha256(target.read_bytes()).hexdigest()[:12]
    return len(rows), total, target, fingerprint


def read_manifest(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) == 2:
            rows[parts[1].strip()] = parts[0].strip()
    return rows


@dataclass
class VerifyResult:
    ok: bool
    code: int                       # 0 一致 / 1 有差异 / 2 没有依据
    total: int = 0
    changed: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    message: str = ""


def verify(root: Path, manifest: Path | None = None) -> VerifyResult:
    root = root.resolve()
    manifest = (manifest or (root / MANIFEST_NAME)).expanduser()
    if not manifest.exists():
        return VerifyResult(
            ok=False, code=2,
            message=(f"找不到清单：{manifest}\n"
                     "没有清单就无法校验——这份东西的完整性没有任何依据。\n"
                     "请向作者索取 MANIFEST.sha256（走另一条渠道），不要凭「看起来正常」就运行。"),
        )

    expected = read_manifest(manifest)
    if not expected:
        return VerifyResult(ok=False, code=2, message="清单是空的，等于没有依据。")

    changed, missing = [], []
    for rel, digest in expected.items():
        target = root / rel
        if not target.is_file():
            missing.append(rel)
        elif sha256_file(target) != digest:
            changed.append(rel)

    extra = [rel for rel, _ in collect_files(root, extra_skip=(manifest,)) if rel not in expected]
    ok = not (changed or missing or extra)
    return VerifyResult(ok=ok, code=0 if ok else 1, total=len(expected),
                        changed=changed, missing=missing, extra=extra)


def render(result: VerifyResult, root: Path) -> str:
    """给人看的一段话。结论在前，证据在后。"""
    if result.code == 2:
        return result.message

    lines = [f"待校验目录：{root}",
             f"清单条数：{result.total}",
             f"一致    ：{result.total - len(result.changed) - len(result.missing)}"]
    for title, items in (("被改过", result.changed), ("缺失", result.missing),
                         ("清单之外多出", result.extra)):
        if items:
            lines.append(f"\n! {title} {len(items)} 个：")
            lines.extend(f"  · {it}" for it in items[:20])
            if len(items) > 20:
                lines.append(f"  … 还有 {len(items) - 20} 个")

    if result.ok:
        lines.append("\n✓ 三项全部一致：没有改动、没有缺失、没有多余文件。可以运行了。")
    else:
        lines.append("\n✗ 这份东西和作者发的不是同一份。")
        lines.append("  处置：不要运行。先从可靠渠道重拿一份，再跑一次本校验。")
        lines.append("  如果重拿后仍然不一致，说明发布环节被污染了——请直接问作者要清单指纹核对。")
    return "\n".join(lines)
