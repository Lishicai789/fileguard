"""fileguard 的 MCP 服务器（stdio · JSON-RPC 2.0 · 零第三方依赖）。

为什么自己写协议层：整个工具的规矩是"运行期只用标准库"，MCP 也一样。
本文件只实现 MCP 的基础子集：initialize / ping / tools/list / tools/call。

怎么用（任何支持 MCP 的客户端）：

    command: python
    args:    ["-m", "fileguard.mcp"]
    cwd:     <仓库根>            # 或者设 PYTHONPATH=<仓库根>，args 可加绝对路径

命令行调试（人/AI 都可直接调）：

    python -m fileguard.mcp --list-tools
    python -m fileguard.mcp --call explain --args '{"name": "png"}'
    python -m fileguard.mcp --call scan --args '{"path": "D:/图库", "only": "mismatch"}'

边界（有意为之）：
   · 暴露的 5 个工具全部**只读**：formats / explain / scan / fix_plan / selfcheck
   · fix_plan 只给"改名计划"（预演），**不落盘**；真正改名请走 CLI（要选方案、过四道闸、留流水）
   · stdout 只走协议行；任何调试输出走 stderr——弄脏 stdout 等于把客户端搞崩
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, core, sniff

ROOT = Path(__file__).resolve().parent.parent
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------
def _text(txt: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": str(txt)}], "isError": bool(error)}


def _json(obj, error: bool = False) -> dict:
    return _text(json.dumps(obj, ensure_ascii=False, indent=1), error=error)


def _has_pillow() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
# 工具实现（全部只读）
# --------------------------------------------------------------------------
def t_formats(args: dict) -> dict:
    items = sniff.formats()
    exts: set[str] = set()
    families: dict[str, list[dict]] = {}
    for f in items:
        exts.update(f.exts)
        exts.update(f.loose)
        families.setdefault(f.family, []).append(
            {"key": f.key, "label": f.label, "exts": ["." + e for e in f.exts]})
    return _json({
        "formats": len(items),
        "probes": len(sniff._ENTRIES),
        "extensions": len(exts),
        "families": families,
    })


def t_explain(args: dict) -> dict:
    raw = str(args.get("name", "")).strip().lower().lstrip(".")
    if not raw:
        return _text("缺少参数 name（扩展名或格式标识，如 png / jpg / docx）", error=True)
    fmt = sniff.get_format(raw)
    if fmt is None:
        return _text(f"未知格式或扩展名：{raw}（用 formats 工具看支持清单）", error=True)
    lines = [f"格式标识：{fmt.key}", f"名称：{fmt.label}", f"家族：{fmt.family}",
             f"扩展名：{', '.join('.' + e for e in fmt.exts)}"]
    if getattr(fmt, "mimes", None):
        lines.append(f"MIME：{', '.join(fmt.mimes)}")
    lines.append(f"首选改名：.{fmt.canonical_ext}")
    return _text("\n".join(lines))


def _collect(args: dict):
    """共用入口：把 path/deep/ext/... 解析成 findings；失败返回 (None, 错误结果)。"""
    raw = args.get("path")
    if not raw:
        return None, _text("缺少参数 path", error=True)
    p = Path(str(raw)).expanduser()
    if not p.exists():
        return None, _text(f"路径不存在：{p}", error=True)
    deep = bool(args.get("deep", False))
    if deep and not _has_pillow():
        return None, _text("deep=true 需要 Pillow，本机未安装：深度校验一处都没跑（可改 deep=false 只做签名校验）",
                           error=True)
    ext = args.get("ext")
    ext_filter = ({x.strip().lower().lstrip(".") for x in str(ext).split(",") if x.strip()}
                  if ext else None)
    findings = core.inspect_many(
        [p], recursive=bool(args.get("recursive", True)), ext_filter=ext_filter, deep=deep,
        include_hidden=bool(args.get("include_hidden", False)))
    only = str(args.get("only", "all")).lower()
    if only == "mismatch":
        findings = [f for f in findings if f.severity >= 3]
    elif only == "issues":
        findings = [f for f in findings if f.severity >= 1]
    return findings, None


def t_scan(args: dict) -> dict:
    findings, err = _collect(args)
    if err:
        return err
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.verdict] = counts.get(f.verdict, 0) + 1
    limit = int(args.get("limit", 200) or 200)
    shown = findings[: max(0, limit)]
    return _json({
        "scanned": len(findings),
        "verdicts": counts,
        "legend": {"ok": "正常", "alias": "兼容扩展名(正常)", "empty": "空文件",
                   "noext": "缺扩展名", "unknown": "认不出(只报告不改名)",
                   "rename": "张冠李戴(建议改名)", "corrupt": "内容损坏"},
        "findings": [core.to_dict(f) for f in shown],
        "truncated": len(findings) > len(shown),
    })


def t_fix_plan(args: dict) -> dict:
    findings, err = _collect(args)
    if err:
        return err
    plan, conflicts = [], []
    for f in findings:
        if not f.needs_fix or not f.target_ext:
            continue
        new = f.path.with_name(f"{f.path.stem}.{f.target_ext}")
        plan.append({
            "from": f.path.name, "to": new.name, "verdict": f.verdict,
            "actual": f.fmt.key if f.fmt else None, "confidence": round(f.confidence, 2),
        })
        if new.exists():
            conflicts.append(new.name)
    return _json({
        "action": "PREVIEW ONLY（只出计划，绝不改任何文件）",
        "planned": len(plan),
        "conflicts_needing_suffix": conflicts,
        "note": "真正改名请用 CLI，由人选择方案并过闸门："
                "python -m fileguard fix <路径> --mode copy|inplace --yes",
        "items": plan[:500],
        "truncated": len(plan) > 500,
    })


def t_selfcheck(args: dict) -> dict:
    from . import selfcheck

    rep = selfcheck.run(ROOT, refresh=bool(args.get("refresh", False)))
    body = selfcheck.render_json(rep) if args.get("json") else selfcheck.render(rep)
    return _text(body + f"\n\nexit_code: {rep.code}", error=rep.code != 0)


TOOLS = [
    {"name": "formats",
     "description": "列出 fileguard 支持的全部格式家族（格式数 / 探测器数 / 扩展名数）。只读。",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "explain",
     "description": "解释一个扩展名或格式标识：真实身份、家族、合法扩展名、首选改名、MIME。只读。",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string", "description": "扩展名或格式 key，如 png / jpg / docx / caj"}},
         "required": ["name"], "additionalProperties": False}},
    {"name": "scan",
     "description": "体检一个路径（文件或目录）：判断扩展名与真实内容是否相符（张冠李戴/损坏/缺扩展名/空文件）。"
                    "只读，不改任何文件。深检用 deep=true（需要 Pillow）。",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string", "description": "文件或目录的绝对路径"},
         "deep": {"type": "boolean", "description": "是否解码深检（需 Pillow；没有会报错而不是静默跳过）"},
         "recursive": {"type": "boolean", "description": "目录是否递归，默认 true"},
         "include_hidden": {"type": "boolean", "description": "是否进点开头的隐藏目录，默认 false"},
         "ext": {"type": "string", "description": "只查这些后缀，逗号分隔，如 jpg,png"},
         "only": {"type": "string", "enum": ["all", "issues", "mismatch"], "description": "只回哪一档"},
         "limit": {"type": "integer", "description": "最多返回多少条 findings，默认 200"}},
         "required": ["path"], "additionalProperties": False}},
    {"name": "fix_plan",
     "description": "给出改名计划（旧名→新名），**只预演不落盘**。真正改名请用 CLI 并让用户选方案。",
     "inputSchema": {"type": "object", "properties": {
         "path": {"type": "string"}, "deep": {"type": "boolean"},
         "recursive": {"type": "boolean"}, "include_hidden": {"type": "boolean"},
         "ext": {"type": "string"}, "only": {"type": "string"}},
         "required": ["path"], "additionalProperties": False}},
    {"name": "selfcheck",
     "description": "运行 fileguard 自检（完整性/闸门/启动器/语法/换行符/样本/MCP/文档对账），返回退出码与报告。只读。",
     "inputSchema": {"type": "object", "properties": {
         "json": {"type": "boolean", "description": "是否返回 JSON"},
         "refresh": {"type": "boolean", "description": "仅在你刚改过源码时用：先重建完整性清单"}},
         "additionalProperties": False}},
]

TOOL_FUNCS = {
    "formats": t_formats,
    "explain": t_explain,
    "scan": t_scan,
    "fix_plan": t_fix_plan,
    "selfcheck": t_selfcheck,
}


# --------------------------------------------------------------------------
# JSON-RPC / MCP 分派
# --------------------------------------------------------------------------
def _error(mid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def handle(msg: dict) -> dict | None:
    """处理一条消息。通知（无 id）返回 None（不回包）。"""
    mid = msg.get("id")
    method = msg.get("method")
    if not isinstance(method, str):
        return _error(mid, -32600, "Invalid Request")

    if method == "initialize":
        want = (msg.get("params") or {}).get("protocolVersion")
        ver = want if want in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[-1]
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": ver,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "fileguard", "version": __version__},
            "instructions": "只读的文件格式体检工具。scan 判断「扩展名与真实内容是否相符」；"
                            "fix_plan 只出改名计划；真正改名走 CLI 并过闸门。",
        }}

    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}

    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        fn = TOOL_FUNCS.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": mid,
                    "result": _text(f"未知工具：{name}（可用：{', '.join(TOOL_FUNCS)}）", error=True)}
        try:
            result = fn(params.get("arguments") or {})
        except Exception as exc:                       # noqa: BLE001 —— 工具边界：一条工具炸了不许搞崩会话
            result = _text(f"工具 {name} 执行失败：{type(exc).__name__}: {exc}", error=True)
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    if mid is not None:
        return _error(mid, -32601, f"Method not found: {method}")
    return None


def _write(obj: dict) -> None:
    sys.stdout.buffer.write(json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


def serve() -> int:
    """stdio 主循环：一行一条 JSON-RPC；EOF 正常退出。"""
    sniff.load_rules()
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", "replace").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _write(_error(None, -32700, "Parse error"))
            continue
        if isinstance(msg, dict):
            resp = handle(msg)
            if resp is not None:
                _write(resp)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m fileguard.mcp",
        description="fileguard MCP server（stdio）。不带参数时以协议模式运行。")
    ap.add_argument("--list-tools", action="store_true", help="列出工具后退出")
    ap.add_argument("--call", metavar="TOOL", help="直接调一个工具并打印文本（调试用）")
    ap.add_argument("--args", default="{}", help="--call 的参数（JSON 字符串）")
    a = ap.parse_args(argv)

    sniff.load_rules()
    if a.list_tools:
        for t in TOOLS:
            print(f"{t['name']:<10} {t['description']}")
        return 0
    if a.call:
        fn = TOOL_FUNCS.get(a.call)
        if fn is None:
            print(f"未知工具：{a.call}（可用：{', '.join(TOOL_FUNCS)}）", file=sys.stderr)
            return 2
        try:
            args = json.loads(a.args)
        except json.JSONDecodeError as exc:
            print(f"--args 不是合法 JSON：{exc}", file=sys.stderr)
            return 2
        res = fn(args if isinstance(args, dict) else {})
        print(res["content"][0]["text"])
        return 1 if res.get("isError") else 0
    return serve()


if __name__ == "__main__":
    sys.exit(main())
