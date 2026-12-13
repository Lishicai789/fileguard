"""命令行入口：fileguard scan / fix / formats / explain"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from . import __version__, core, integrity, report, selfcheck, sniff


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("paths", nargs="+", help="文件或文件夹")
    p.add_argument("-r", "--recursive", action="store_true", default=True, help="递归子目录（默认开启）")
    p.add_argument("--no-recursive", dest="recursive", action="store_false", help="只看当前层")
    p.add_argument("-e", "--ext", help="只检查指定扩展名，逗号分隔，如 png,jpg")
    p.add_argument("--deep", action="store_true", help="深度校验：真正解码一次（需 Pillow），可揪出损坏文件")
    p.add_argument("--include-hidden", action="store_true",
                   help="连点开头的隐藏目录一起扫（默认跳过，避免碰浏览器缓存）")



# ---------------------------------------------------------------- 闸门
FONT_HINT = "pip install pillow"


def _gate_dependency(deep: bool) -> bool:
    """进门闸：开跑前先探依赖。不通就退出码 3——那表示"根本没开始"，不是"跑坏了"。"""
    if not deep:
        return True
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        print("⛔ 依赖不通：--deep 需要 Pillow，当前环境没装。")
        print(f"   深度校验一处都没跑（不是失败，是没开始）。装法：{FONT_HINT}")
        print("   现在能做的：去掉 --deep，只做签名校验，其余功能不受影响。")
        return False


def _gate_output_dir(target: Path, source: Path | None = None) -> str | None:
    """输出目录三道硬拦：盘根 / 用户主目录 / 桌面·下载 / 与源目录相同。"""
    try:
        p = target.resolve()
    except OSError:
        return None
    home = Path.home().resolve()
    if p.parent == p:
        return "目标是盘根目录"
    if p == home:
        return "目标是用户主目录"
    if p in (home / "Desktop", home / "Downloads"):
        return f"目标是{p.name}（上次事故就是这么来的：成品和用户文件混在一起）"
    if source is not None:
        try:
            if p == source.resolve():
                return "输出目录和源目录是同一个（会把副本堆回原处，并非另存）"
        except OSError:
            pass
    return None


def _gate_disk(target_dir: Path, need_bytes: int) -> str | None:
    """磁盘水位闸：水位 = 需要 / 可用，超过 90% 直接拦。

    "写到一半磁盘满"是这类工具最常见的最后一步失败——前面全成功，用户拿到半个目录。
    """
    try:
        usage = shutil.disk_usage(target_dir)
    except OSError as exc:
        return f"无法读取目标盘空间：{exc}"
    if usage.free <= 0:
        return "目标盘可用空间为 0"
    ratio = need_bytes / usage.free
    if ratio > 0.9:
        return (f"磁盘水位 {ratio * 100:.1f}%（需 {report.human_size(need_bytes)} / "
                f"可用 {report.human_size(usage.free)}）超过 90%，拒绝开工")
    return None


def _progress_printer(quiet: bool = False):
    """心跳：只在交互终端里刷，2 秒一行，不污染被重定向的输出。"""
    state = {"last": 0.0, "shown": False}

    def cb(i: int, path) -> None:
        if quiet or not sys.stdout.isatty():
            return
        now = time.time()
        if now - state["last"] >= 2.0:
            state["last"] = now
            state["shown"] = True
            print(f"\r  已扫描 {i} 个文件…", end="", flush=True)

    def clear() -> None:
        if state["shown"]:
            print("\r" + " " * 24 + "\r", end="", flush=True)

    return cb, clear


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="fileguard",
        description="文件体检官 · 不信扩展名，只信字节。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：\n"
               "  fileguard scan D:/图库\n"
               "  fileguard scan D:/图库 -e png,jpg --deep\n"
               "  fileguard fix  D:/图库 --copy-to D:/图库_修正\n"
               "  fileguard fix  D:/图库 --apply\n",
    )
    ap.add_argument("-v", "--version", action="version", version=f"fileguard {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="扫描并出体检报告（只读，不改任何文件）")
    _add_common(s)
    s.add_argument("--only-issues", action="store_true", help="只显示有问题的文件")
    s.add_argument("--only-mismatch", action="store_true", help="只看「错配 / 损坏」，跳过空文件与认不出的")
    s.add_argument("--json", metavar="FILE", help="结果另存为 JSON")
    s.add_argument("--csv", metavar="FILE", help="结果另存为 CSV（Excel 可直接打开）")
    s.add_argument("-q", "--quiet", action="store_true", help="只输出汇总，不刷明细")
    s.add_argument("--max-show", type=int, default=200, help="明细最多显示多少行，默认 200")

    f = sub.add_parser("fix", help="按体检结论纠正扩展名，两种方案任选（默认只预演，不落盘）")
    _add_common(f)
    f.add_argument("-m", "--mode", choices=["preview", "copy", "inplace"], default=None,
                   help="preview=只看不改（默认） copy=方案1 另存副本 inplace=方案2 原地改名")
    f.add_argument("--out", metavar="DIR", help="方案1 的目标文件夹（不给则自动建 <原目录>_已修正）")
    f.add_argument("--copy-to", metavar="DIR", help="同 --out（兼容旧写法）")
    f.add_argument("--apply", action="store_true", help="同 --mode inplace（兼容旧写法）")
    f.add_argument("--yes", action="store_true", help="跳过原地改名的二次确认")
    f.add_argument("--log", metavar="FILE", help="操作流水写入 JSONL；原地改名时默认自动记录")

    sub.add_parser("formats", help="列出所有已启用规则的格式")

    sc = sub.add_parser("selfcheck", help="一条命令跑完：完整性 + 闸门 + 小样本回归")
    sc.add_argument("--refresh", action="store_true",
                    help="先按当前文件重建清单再自检（只有确实刚改过源码时才用）")
    sc.add_argument("--json", action="store_true", help="输出 JSON（给 agent 解析）")

    v = sub.add_parser("verify", help="完整性自检：改没改 / 少没少 / 多没多")
    v.add_argument("root", nargs="?", default=None, help="要校验的目录，默认本工具所在目录")
    v.add_argument("--manifest", default=None, help="清单路径，默认 <root>/MANIFEST.sha256")

    e = sub.add_parser("explain", help="解释某个格式的身份特征")
    e.add_argument("key", help="格式标识，如 png / jpeg / heic")

    return ap


def cmd_scan(args) -> int:
    if not _gate_dependency(args.deep):
        return 3
    ext_filter = None
    if args.ext:
        ext_filter = {x.strip().lower().lstrip(".") for x in args.ext.split(",") if x.strip()}

    cb, clear = _progress_printer(args.quiet)
    findings = core.inspect_many(args.paths, args.recursive, ext_filter, args.deep,
                                 include_hidden=args.include_hidden, progress=cb)
    clear()

    if args.only_mismatch:
        shown = [f for f in findings if f.severity >= 3]
    elif args.only_issues:
        shown = [f for f in findings if f.severity >= 1]
    else:
        shown = findings

    if not args.quiet and shown:
        print(report.render_table(shown[: args.max_show]))
        if len(shown) > args.max_show:
            print(f"… 还有 {len(shown) - args.max_show} 行未显示（用 --max-show 调整）")
        print()
    print(report.render_summary(findings))

    if args.deep:
        skipped = {f.fmt.family for f in findings
                   if f.fmt and f.fmt.family in core.NO_DECODE_FAMILIES}
        if skipped:
            print("注：音视频 / 压缩包 / 3D 模型只做签名校验，不作解码验证"
                  "（这是明确的取舍，报告里的「说明」列会逐条标注）。")

    if args.json:
        Path(args.json).write_text(report.to_json(findings), encoding="utf-8")
        print(f"JSON 已保存：{args.json}")
    if args.csv:
        Path(args.csv).write_text(report.to_csv(findings), encoding="utf-8-sig")
        print(f"CSV 已保存：{args.csv}")

    return 1 if any(f.severity >= 3 for f in findings) else 0


def _ask_mode(count: int) -> str:
    """交互终端里让用户自己选。两种方案摆在桌面上，谁都不替谁做主。"""
    print(f"\n发现 {count} 个文件的扩展名与内容不符。请选择处理方式：\n")
    print("  [1] 方案一 · 另存副本 —— 改正后的文件放进新文件夹，原文件一个字节都不动（推荐）")
    print("  [2] 方案二 · 原地改名 —— 直接改原文件名，会留一份流水可回溯")
    print("  [3] 只看不改   —— 到此为止，什么都不动\n")
    while True:
        try:
            choice = input("请输入 1 / 2 / 3（直接回车 = 1）：").strip() or "1"
        except EOFError:
            return "preview"
        if choice in ("1", "2", "3"):
            return {"1": "copy", "2": "inplace", "3": "preview"}[choice]
        print("  只认 1、2、3 哦。")


def _resolve_mode(args, todo) -> str:
    if args.copy_to or args.out:
        return "copy"
    if args.apply:
        return "inplace"
    if args.mode:
        return args.mode
    if sys.stdin.isatty() and todo:
        return _ask_mode(len(todo))
    return "preview"


def _default_out(paths, todo) -> Path:
    base = Path(paths[0]).expanduser()
    if not base.is_dir():
        base = base.parent
    return base.parent / f"{base.name}_已修正"


def cmd_fix(args) -> int:
    if not _gate_dependency(args.deep):
        return 3
    ext_filter = None
    if args.ext:
        ext_filter = {x.strip().lower().lstrip(".") for x in args.ext.split(",") if x.strip()}

    cb, clear = _progress_printer()
    findings = core.inspect_many(args.paths, args.recursive, ext_filter, args.deep,
                                 include_hidden=args.include_hidden, progress=cb)
    clear()
    todo = [f for f in findings if f.needs_fix]

    if not todo:
        print(report.render_summary(findings))

    if args.deep:
        skipped = {f.fmt.family for f in findings
                   if f.fmt and f.fmt.family in core.NO_DECODE_FAMILIES}
        if skipped:
            print("注：音视频 / 压缩包 / 3D 模型只做签名校验，不作解码验证"
                  "（这是明确的取舍，报告里的「说明」列会逐条标注）。")
        print("没有需要纠正扩展名的文件。")
        return 0

    mode = _resolve_mode(args, todo)

    print(f"待处理 {len(todo)} 个文件\n")
    name_w = max((len(f.path.name) for f in todo[:30]), default=10)
    for f in todo[:30]:
        arrow = "->" if f.path.suffix else " +"
        label = f.fmt.label if f.fmt else f.detail.replace("实为 ", "")
        print(f"  {f.path.name:<{name_w}}  {arrow}  {f.path.stem}.{f.target_ext}    （{label}）")
    if len(todo) > 30:
        print(f"  … 还有 {len(todo) - 30} 个")

    if mode == "preview":
        print("\n【方案三 · 只看不改】没有任何文件被改动。")
        print("  想落盘就二选一：")
        print("    方案一（推荐）  --mode copy     改正后的副本进新文件夹，原件不动")
        print("    方案二          --mode inplace  直接改原文件名（会留流水）")
        return 0

    if mode == "copy":
        target_dir = Path(args.copy_to or args.out).expanduser() if (args.copy_to or args.out) else _default_out(args.paths, todo)

        # 闸 1：目录黑名单
        src_dir = Path(args.paths[0]).expanduser()
        src_dir = src_dir if src_dir.is_dir() else src_dir.parent
        bad = _gate_output_dir(target_dir, src_dir)
        if bad:
            print(f"⛔ 输出目录被拦：{bad}")
            print(f"  当前指定：{target_dir}")
            print("  换个路径重来，例如 --out D:/图库_已修正")
            return 3

        # 闸 2：磁盘水位（先建目录再量，否则量的是不存在的盘）
        target_dir.mkdir(parents=True, exist_ok=True)
        need = sum(f.size for f in todo)
        short = _gate_disk(target_dir, need)
        if short:
            print(f"⛔ 磁盘闸：{short}")
            print("  两条备选：① 换一个有空间的盘存放副本；")
            print("            ② 先用 -e 限定格式分批处理，或挑子目录先跑。")
            return 3
        print("\n【方案一 · 另存副本】")
        print(f"  目标文件夹：{target_dir}")
        print(f"  预计写入：{report.human_size(need)}")
        print("  原文件：一个字节都不会动 ✔")
        outcome = core.apply_fixes(todo, mode="copy", copy_to=str(target_dir))
        results = outcome.results
        log_path = Path(args.log) if args.log else None
    else:
        print("\n【方案二 · 原地改名】")
        print("  原文件名会被改掉，但不会删除任何文件，改不动的会保留原名并报错。")
        if not args.yes:
            if sys.stdin.isatty():
                try:
                    ans = input(f"  确认原地改名这 {len(todo)} 个文件？(y/N) ").strip().lower()
                except EOFError:
                    ans = ""
                if ans not in ("y", "yes"):
                    print("  已取消，未改动任何文件。")
                    return 0
            else:
                print("  需要二次确认：请加 --yes 表示你确实要改原文件名。")
                print("  （当前不是交互终端，我不会替你做这个决定。）")
                return 0
        outcome = core.apply_fixes(todo, mode="rename")
        results = outcome.results
        if args.log:
            log_path = Path(args.log)
        else:
            base = Path(args.paths[0]).expanduser()
            base = base if base.is_dir() else base.parent
            stamp = time.strftime("%Y%m%d_%H%M%S")
            log_path = base / f"fileguard_改名流水_{stamp}.jsonl"

    ok = sum(1 for r in results if r.ok)
    fail = [r for r in results if not r.ok]
    print(f"\n已完成 {ok} 个，失败 {len(fail)} 个。")
    for r in fail:
        print(f"  ✗ {r.src.name} → {r.dst.name}：{r.error}")

    if log_path:
        core.write_log(results, log_path)
        print(f"操作流水：{log_path}")

    if outcome.stopped:
        print(f"\n⛔ 提前停手：{outcome.stopped}")
        return 2

    return 1 if fail else 0


def cmd_formats(args) -> int:
    items = sniff.formats()
    families: dict[str, list[sniff.Format]] = {}
    for f in items:
        families.setdefault(f.family, []).append(f)
    names = {"image": "图片", "document": "文档", "sheet": "表格", "text": "文本",
             "font": "字体", "design": "设计", "model": "3D 与 CAD",
             "media": "音视频", "archive": "压缩包与镜像", "sample": "样板"}
    for fam, group in families.items():
        print(f"\n【{names.get(fam, fam)}】共 {len(group)} 种")
        for f in group:
            if len(f.exts) > 8:
                exts = ", ".join("." + e for e in f.exts[:8]) + f" … 等 {len(f.exts)} 种"
            else:
                exts = ", ".join("." + e for e in f.exts)
            print(f"  {f.key:<10} {f.label:<34} {exts}")
    print()
    return 0


def cmd_explain(args) -> int:
    key = args.key.lower().lstrip(".")
    fmt = sniff.get_format(key)
    if fmt is None:
        print(f"没有名为 {key} 的格式规则。用 `fileguard formats` 看看有哪些。")
        return 2
    print(f"格式标识：{fmt.key}")
    print(f"名称：    {fmt.label}")
    print(f"家族：    {fmt.family}")
    print(f"合法扩展名：{', '.join('.' + e for e in fmt.exts)}")
    if fmt.mimes:
        print(f"MIME：    {', '.join(fmt.mimes)}")
    print(f"改名首选：.{fmt.canonical_ext}")
    return 0


def cmd_selfcheck(args) -> int:
    """一条命令跑完所有自检。agent 每次开工先跑它，结论只有一个退出码。"""
    root = Path(__file__).resolve().parent.parent
    report = selfcheck.run(root, refresh=args.refresh)
    print(selfcheck.render_json(report) if args.json else selfcheck.render(report))
    return report.code


def cmd_verify(args) -> int:
    """完整性自检。默认查工具自己——这条是给 agent 开跑前自己用的，不是让用户点。"""
    root = (Path(args.root).expanduser() if args.root
            else Path(__file__).resolve().parent.parent)
    result = integrity.verify(root, Path(args.manifest).expanduser() if args.manifest else None)
    print(integrity.render(result, root))
    if result.code == 1:
        print("\n提示：如果你自己刚改过源码，重新生成清单即可：python make_manifest.py")
    return result.code


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    sniff.load_rules()

    handler = {
        "scan": cmd_scan,
        "fix": cmd_fix,
        "formats": cmd_formats,
        "verify": cmd_verify,
        "selfcheck": cmd_selfcheck,
        "explain": cmd_explain,
    }[args.cmd]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
