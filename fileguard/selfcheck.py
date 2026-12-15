"""一条命令跑完所有自检：完整性 → 闸门 → 小样本回归。

为什么要有它：这些检查分散在四处（清单、闸门、启动器与语法、四套样本），
靠"记得跑"就等于不跑。agent 每次开工先跑这一条，结论只有一个退出码。

    python -m fileguard selfcheck              # 全跑
    python -m fileguard selfcheck --refresh    # 先按当前文件重建清单，再全跑
    python -m fileguard selfcheck --json       # 机器可读

退出码：0 全过 / 1 有问题 / 2 环境不全（缺样本、缺清单）

关于 --refresh 的分寸：**它绝不自动执行**。
清单不一致有两种可能——你自己改过源码，或有人动过手脚。自动重建会把后者也一起"洗白"。
所以只有当人（或 agent 在明确知道刚改过代码时）显式加 --refresh，才重建。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import core, integrity


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""
    skipped: bool = False


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    fingerprint: str = ""
    manifest_rebuilt: bool = False

    @property
    def ok(self) -> bool:
        return all(c.ok or c.skipped for c in self.checks)

    @property
    def code(self) -> int:
        if any("缺样本" in c.detail or "没有清单" in c.detail for c in self.checks):
            return 2
        return 0 if self.ok else 1


def _tally(findings: list[core.Finding]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in findings:
        out[f.verdict] = out.get(f.verdict, 0) + 1
    return out


def _fmt_tally(t: dict[str, int]) -> str:
    order = ["ok", "alias", "empty", "noext", "unknown", "rename", "corrupt"]
    labels = {"ok": "正常", "alias": "别名", "empty": "空", "noext": "缺扩展名",
              "unknown": "认不出", "rename": "错配", "corrupt": "损坏"}
    return "  ".join(f"{labels.get(k, k)}{t[k]}" for k in order if t.get(k))


def _check_integrity(root: Path, refresh: bool) -> tuple[Check, str]:
    rebuilt = False
    if refresh:
        try:
            _, _, _, fp = integrity.write_manifest(root)
            rebuilt = True
        except ValueError as exc:
            return Check("完整性", False, f"重建清单失败：{exc}"), ""
    else:
        fp = ""

    result = integrity.verify(root)
    if result.code == 2:
        return Check("完整性", False, "没有清单——无法确认这份是不是原版"), fp
    if result.ok:
        return Check("完整性", True, f"{result.total} 个文件一致"), fp
    problems = []
    if result.changed:
        problems.append(f"改过 {len(result.changed)}")
    if result.missing:
        problems.append(f"缺失 {len(result.missing)}")
    if result.extra:
        problems.append(f"多出 {len(result.extra)}")
    tail = ("（刚用 --refresh 重建过，若仍报差异请检查上面三项）" if rebuilt else
            "（若你刚改过源码，用 --refresh 重建清单）")
    return Check("完整性", False, "、".join(problems) + tail), fp


def _check_gates(root: Path) -> Check:
    script = root / "tests" / "check_gates.py"
    if not script.exists():
        return Check("闸门", False, "缺 tests/check_gates.py")
    try:
        proc = subprocess.run([sys.executable, str(script)], cwd=str(root),
                              capture_output=True, text=True, timeout=180, check=False)
    except subprocess.TimeoutExpired:
        return Check("闸门", False, "跑超时（180 秒）")
    passed = proc.returncode == 0
    last = ""
    for line in reversed(proc.stdout.strip().splitlines()):
        if line.strip():
            last = line.strip()
            break
    return Check("闸门", passed, last or f"退出码 {proc.returncode}")


def _check_syntax(root: Path) -> Check:
    """语法检查：只用标准库 compile()，不装任何东西、不给用户派任务。

    它只回答一个问题：这份工具自己还能不能跑起来。
    至于"代码写得好不好"——不关本工具的事，本工具只负责看文件格式。
    """
    targets = [p for p in (root / "fileguard", root / "tools") if p.is_dir()]
    py_files = [p for d in targets for p in d.rglob("*.py")]
    py_files += sorted(root.glob("*.py")) + sorted((root / "tests").glob("*.py"))

    bad = []
    for p in py_files:
        try:
            compile(p.read_text(encoding="utf-8"), str(p), "exec")
        except SyntaxError as exc:
            bad.append(f"{p.name}:{exc.lineno}")
    if bad:
        return Check("语法", False, "编译失败：" + "、".join(bad[:3]))
    return Check("语法", True, f"{len(py_files)} 个 .py 均可编译")


MCP_TOOLS = {"formats", "explain", "scan", "fix_plan", "selfcheck"}


def _check_mcp(root: Path) -> Check:
    """MCP 协议冒烟：真起一个子进程，initialize → tools/list → tools/call。

    为什么要有它：客户端只认协议。stdout 多打印一行日志、或者少回一个 id，
    AI 那边就是"这个工具是死的"——而你在本机用 CLI 测永远看不出来。
    """
    import subprocess as sp

    def req(i: int, method: str, params: dict) -> str:
        return json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params},
                          ensure_ascii=False)

    payload = "\n".join([
        req(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "selfcheck", "version": "1"}}),
        req(2, "tools/list", {}),
        req(3, "tools/call", {"name": "explain", "arguments": {"name": "png"}}),
    ]) + "\n"
    try:
        proc = sp.run([sys.executable, "-m", "fileguard.mcp"], cwd=str(root), input=payload,
                      capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    except (OSError, sp.TimeoutExpired) as exc:
        return Check("MCP", False, f"子进程起不来：{type(exc).__name__}")

    got: dict[int, dict] = {}
    for ln in proc.stdout.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            m = json.loads(ln)
        except json.JSONDecodeError:
            continue
        if isinstance(m, dict) and isinstance(m.get("id"), int):
            got[m["id"]] = m

    init = got.get(1, {}).get("result", {})
    if init.get("serverInfo", {}).get("name") != "fileguard":
        head = (proc.stdout.splitlines() or ["(空)"])[0][:50]
        return Check("MCP", False, f"initialize 无有效响应（stdout 首行：{head}）")
    tools = {t.get("name") for t in got.get(2, {}).get("result", {}).get("tools", [])}
    if not MCP_TOOLS <= tools:
        return Check("MCP", False, "工具缺：" + "、".join(sorted(MCP_TOOLS - tools)))

    call = got.get(3, {}).get("result", {})
    body = "".join(c.get("text", "") for c in call.get("content", []))
    if call.get("isError") or "png" not in body.lower():
        return Check("MCP", False, f"explain(png) 返回异常：{body[:50] or '(空)'}")
    if proc.stderr.strip():
        return Check("MCP", False, f"stdout 干净但 stderr 有杂音：{proc.stderr.strip()[:50]}")
    return Check("MCP", True, f"stdio 握手 + {len(tools)} 个只读工具 + explain(png) 可用")


TEXT_SUFFIX = {".py", ".md", ".txt", ".html", ".json", ".yaml", ".sha256",
               ".bat", ".sh", ".command"}


def _check_eol(root: Path) -> Check:
    """换行符必须是 LF：CRLF 会让"清单逐字节校验"和 git 仓库对不上。

    查的是 integrity.collect_files() —— 与完整性清单同一份文件集合，
    所以样本、缓存、第三方大文件自动排除，不会误伤。
    """
    from . import integrity

    bad = []
    for rel, _ in integrity.collect_files(root):
        p = root / rel
        if p.suffix.lower() not in TEXT_SUFFIX and p.name not in (".gitignore", ".gitattributes", "LICENSE"):
            continue
        if b"\r\n" in p.read_bytes():
            bad.append(rel)
    if bad:
        return Check("换行符", False,
                     f"{len(bad)} 个文本文件含 CRLF：" + "、".join(bad[:3])
                     + "（会让清单与仓库字节对不上）")
    return Check("换行符", True, "全部文本文件为 LF")


def _check_docs(root: Path, checks_count: int) -> Check:
    """文档对账：文档里写的数字必须等于代码里的事实。

    放在最后一项，是因为它要引用"本次一共几项自检"——包括它自己。
    """
    from . import docs_audit

    rep = docs_audit.audit(root, checks=checks_count)
    if rep.ok:
        return Check("文档对账", True,
                     f"{len(rep.checked)} 份文档 · {rep.live.rules} 格式 / "
                     f"{rep.live.files} 文件 / {checks_count} 项自检")
    return Check("文档对账", False, "；".join(rep.issues[:3]))


def _check_launchers(root: Path) -> Check:
    """启动器要挨三种检查：
    · .bat        —— 纯 ASCII。cmd 在 65001 代码页下会把非 ASCII 行读错，把半句话当命令执行。
    · .sh/.command —— 必须 LF。CRLF 会让 shebang 变成 /bin/bash^M，脚本根本不启动。
    · 全部        —— 必须有 shebang（脚本类）；否则双击/直接执行都不认。
    """
    bats = sorted(root.glob("*.bat"))
    shells = sorted(root.glob("*.sh")) + sorted(root.glob("*.command"))
    if not bats and not shells:
        return Check("启动器", False, "没找到任何启动器")

    problems: list[str] = []
    for p in bats:
        try:
            p.read_bytes().decode("ascii")
        except UnicodeDecodeError as exc:
            problems.append(f"{p.name} 含非 ASCII（第 {exc.start} 字节）")

    for p in shells:
        data = p.read_bytes()
        try:
            data.decode("ascii")
        except UnicodeDecodeError as exc:
            problems.append(f"{p.name} 含非 ASCII（第 {exc.start} 字节）")
        if b"\r\n" in data:
            problems.append(f"{p.name} 含 CRLF（shebang 会变成 /bin/bash^M，脚本起不来）")
        if not data.startswith(b"#!"):
            problems.append(f"{p.name} 缺 shebang")

    if problems:
        return Check("启动器", False, "；".join(problems[:4]))

    detail = []
    if bats:
        detail.append(f"{len(bats)} 个 .bat 纯 ASCII")
    if shells:
        detail.append(f"{len(shells)} 个 sh/command 均 LF+shebang")
    return Check("启动器", True, "；".join(detail))


def _check_suites(root: Path, expected: dict) -> list[Check]:
    checks: list[Check] = []
    plan = expected.get("suites", {})

    for name, spec in plan.items():
        if name == "meta" or not isinstance(spec, dict) or "files" not in spec:
            continue
        path = root / "tests" / name
        generated = ""
        if not path.exists() or not any(path.iterdir()):
            # 样本不入库（见 .gitignore）。缺失时先自动补齐，别让人自己去翻脚本名。
            gen = spec.get("generator")
            if gen and (root / "tests" / gen).exists():
                try:
                    subprocess.run([sys.executable, str(root / "tests" / gen)],
                                   cwd=str(root), capture_output=True, timeout=180, check=False)
                    generated = gen
                except subprocess.TimeoutExpired:
                    generated = ""
            # 生成完必须重新看一眼：生成了就继续查，没生成才判失败
            if not path.exists() or not any(path.iterdir()):
                if spec.get("optional"):
                    checks.append(Check(f"样本 {name}", True, "未提供（可选套件，跳过）", skipped=True))
                else:
                    checks.append(Check(f"样本 {name}", False, "缺样本（先跑 tests/make_*_samples.py）"))
                continue
        deep = bool(spec.get("deep"))
        shallow_note = ""
        if deep:
            try:
                import PIL  # noqa: F401
            except Exception:                          # 无 Pillow：深检本来就跑不了
                if spec.get("verdicts_no_deep"):
                    deep = False
                    spec = {**spec, "verdicts": spec["verdicts_no_deep"]}
                    shallow_note = "（缺 Pillow：按签名档比对）"
        findings = core.inspect_many([path], deep=deep)
        # 可选套件：第三方样本没下载时文件数会少，这不是失败，是没装齐
        if spec.get("optional") and len(findings) < spec.get("files", 0):
            checks.append(Check(f"样本 {name}", True,
                                f"只找到 {len(findings)}/{spec['files']} 个（第三方样本未下载，跳过）",
                                skipped=True))
            continue
        got = _tally(findings)
        want = {k: v for k, v in spec.get("verdicts", {}).items() if v}
        ok = len(findings) == spec.get("files") and got == want
        if ok:
            note = (f"（{generated} 自动补齐）" if generated else "") + shallow_note
            checks.append(Check(f"样本 {name}", True, f"{len(findings)} 个：{_fmt_tally(got)}{note}"))
        else:
            diff = []
            if len(findings) != spec.get("files"):
                diff.append(f"文件数 {len(findings)}≠{spec.get('files')}")
            for key in set(got) | set(want):
                if got.get(key, 0) != want.get(key, 0):
                    diff.append(f"{key} {got.get(key, 0)}≠{want.get(key, 0)}")
            checks.append(Check(f"样本 {name}", False, "；".join(diff)))
    return checks


def run(root: Path, refresh: bool = False) -> Report:
    root = root.resolve()
    report = Report(manifest_rebuilt=refresh)

    integrity_check, _ = _check_integrity(root, refresh)
    report.checks.append(integrity_check)

    # 无论是否重建，都报出当前清单指纹——agent 汇报时能带上"核对过哪一份"
    mf = root / integrity.MANIFEST_NAME
    if mf.exists():
        report.fingerprint = hashlib.sha256(mf.read_bytes()).hexdigest()[:12]

    report.checks.append(_check_gates(root))
    report.checks.append(_check_launchers(root))
    report.checks.append(_check_syntax(root))
    report.checks.append(_check_eol(root))

    exp_path = root / "tests" / "expected.json"
    if exp_path.exists():
        try:
            expected = json.loads(exp_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            report.checks.append(Check("基准", False, f"tests/expected.json 解析失败：{exc}"))
            expected = {}
        report.checks.extend(_check_suites(root, expected))
    else:
        report.checks.append(Check("基准", False, "缺 tests/expected.json"))

    report.checks.append(_check_mcp(root))

    # 最后一项：文档里的数字与代码对账（含它自己这一项）
    report.checks.append(_check_docs(root, len(report.checks) + 1))
    return report


def render(report: Report) -> str:
    lines = ["自检报告", "=" * 46]
    for i, c in enumerate(report.checks, 1):
        mark = "✓" if c.ok else ("- " if c.skipped else "✗")
        lines.append(f"{i}. {mark} {c.name:<16} {c.detail}")

    passed = sum(1 for c in report.checks if c.ok)
    lines.append("=" * 46)
    if report.manifest_rebuilt:
        lines.append("清单已按当前文件重建（--refresh）")
    if report.fingerprint:
        lines.append(f"清单指纹：{report.fingerprint}")
    lines.append(f"结论：{'全部通过' if report.ok else '有问题'}（{passed}/{len(report.checks)}）")
    if not report.ok:
        lines.append("处置：先看上面 ✗ 那一行；改完重跑本命令。")
    return "\n".join(lines)


def render_json(report: Report) -> str:
    return json.dumps({
        "ok": report.ok,
        "exit_code": report.code,
        "manifest_rebuilt": report.manifest_rebuilt,
        "fingerprint": report.fingerprint,
        "checks": [{"name": c.name, "ok": c.ok, "detail": c.detail, "skipped": c.skipped}
                   for c in report.checks],
    }, ensure_ascii=False, indent=2)
