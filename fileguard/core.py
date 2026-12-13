"""判定与处置：扫描 → 量刑 → 改名/另存。"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from . import ole, sniff

# 判定档位（严重程度从轻到重）
VERDICT_ORDER = {"ok": 0, "alias": 0, "empty": 1, "noext": 1, "unknown": 2, "rename": 3, "corrupt": 4}

VERDICT_LABEL = {
    "ok": "正常",
    "alias": "别名",
    "empty": "空文件",
    "noext": "缺扩展名",
    "unknown": "认不出",
    "rename": "张冠李戴",
    "corrupt": "内容损坏",
}

# Pillow 能真正解码的格式（其余只做签名校验）
PILLOW_OK = {"png", "jpeg", "gif", "bmp", "tiff", "webp", "ico", "psd", "pnm", "tga", "jp2", "dds", "jxl"}

# 这些扩展名的底层都是 ZIP 套壳：容器坏了 = 文件损坏，不能用改名"治疗"
ZIP_FAMILY_EXTS = {
    "docx", "docm", "dotx", "dotm", "xlsx", "xlsm", "xltx", "xltm", "xlsb",
    "pptx", "pptm", "ppsx", "potx", "odt", "ott", "ods", "ots", "odp", "otp",
    "epub", "zip", "jar", "apk", "whl", "vsdx", "xps", "oxps",
    "pages", "numbers", "key", "sketch", "xmind", "cbz", "enex",
}

SKIP_DIRS = {".git", ".svn", ".hg", "__pycache__", "node_modules", ".workbuddy", "$RECYCLE.BIN", "System Volume Information"}


@dataclass
class Finding:
    path: Path
    size: int
    ext: str                    # 规范化后的扩展名（小写、无点）
    raw_suffix: str             # 原始后缀
    verdict: str
    fmt: sniff.Format | None = None
    confidence: float = 0.0
    hints: list[str] = field(default_factory=list)
    detail: str = ""            # 尺寸/像素等附加信息
    target_ext: str = ""        # 建议的新扩展名

    @property
    def severity(self) -> int:
        return VERDICT_ORDER.get(self.verdict, 2)

    @property
    def needs_fix(self) -> bool:
        return self.verdict in ("rename", "noext")



_CACHE: dict[str, set[str]] = {}


def known_binary_exts() -> set[str]:
    """所有"有明确二进制/视觉签名"的扩展名集合（text 规则除外）。

    用模块级 dict 做缓存而不是 `global`：后者既难测试，也容易在多线程下踩坑。
    """
    cached = _CACHE.get("binary")
    if cached is None:
        cached = _CACHE["binary"] = set()
        for fmt in sniff.formats():
            if fmt.key != "text":
                cached.update(fmt.exts)
                cached.update(fmt.loose)
    return cached


def iter_files(paths: Iterable[str | Path], recursive: bool = True,
               ext_filter: set[str] | None = None, include_hidden: bool = False):
    seen: set[Path] = set()
    for raw in paths:
        p = Path(raw).expanduser()
        if not p.exists():
            continue
        candidates = []
        if p.is_dir():
            pattern = "**/*" if recursive else "*"
            candidates = [c for c in p.glob(pattern) if c.is_file()]
        elif p.is_file():
            candidates = [p]
        for c in candidates:
            if c in seen:
                continue
            seen.add(c)
            # 默认跳过点开头的隐藏目录：那里多是浏览器缓存、程序内部状态，
            # 改名不但没意义，还可能把软件弄坏。用户显式指定该目录本身时除外。
            if not include_hidden:
                try:
                    rel_parts = c.relative_to(p).parts
                except ValueError:
                    rel_parts = c.parts
                if any(part.startswith(".") for part in rel_parts[:-1]):
                    continue
            if any(part in SKIP_DIRS for part in c.parts):
                continue
            if c.name.startswith("~$"):
                continue
            if ext_filter is not None and c.suffix.lower().lstrip(".") not in ext_filter:
                continue
            yield c


# 这些家族只做签名校验。解码验证（音视频探轨道、压缩包试解压、3D 验拓扑）
# 是明确放弃的能力：体积大、依赖重、收益低。要如实告诉用户，不能假装验过。
NO_DECODE_FAMILIES = {"media", "archive", "model"}
NO_DECODE_NOTE = "只验签名，不做解码验证"

_ZIP_KEYS = {"docx", "xlsx", "pptx", "xlsb", "odt", "ods", "odp", "epub", "zip"}
_OLE_KEYS = {"doc", "xls", "ppt", "msg", "ole2"}


def _deep_document(path: Path, fmt: sniff.Format) -> tuple[str, str]:
    """文档/表格的深度校验：ZIP 套壳看清单完整性，OLE2 看目录流，PDF 看尾部标记。"""
    import zipfile

    if fmt.key in _ZIP_KEYS:
        try:
            with zipfile.ZipFile(path) as zf:
                count = len(zf.namelist())
            return "", f"{count} 个内部条目"
        except zipfile.BadZipFile as exc:
            return f"ZIP 容器损坏：{exc}", ""
        except Exception as exc:                       # noqa: BLE001
            return f"读取失败：{type(exc).__name__}: {exc}", ""

    if fmt.key in _OLE_KEYS:
        try:
            names = ole.stream_names(path)
            return "", f"{len(names)} 个内部流"
        except ole.OleError as exc:
            return f"复合文档结构异常：{exc}", ""
        except OSError as exc:
            return f"读取失败：{exc}", ""

    if fmt.key == "pdf":
        with path.open("rb") as fh:
            fh.seek(max(0, path.stat().st_size - 2048))
            tail = fh.read()
        if b"%%EOF" in tail:
            return "", "尾部标记完整"
        return "", "尾部未见 %%EOF，文件可能被截断"

    if fmt.key in ("csv", "tsv"):
        raw = path.read_bytes()[:400_000]
        lines = [ln for ln in raw.decode("utf-8", errors="ignore").splitlines() if ln.strip()]
        cols = max((ln.count("," if fmt.key == "csv" else "\t") for ln in lines), default=0) + 1
        return "", f"约 {len(lines)} 行 × {cols} 列"

    return "", ""


def _deep(path: Path, fmt: sniff.Format) -> tuple[str, str]:
    """深度校验。返回 (结论, 附加信息)。结论：'' 正常 / 'skip' 跳过 / 错误描述。"""
    if fmt.family in NO_DECODE_FAMILIES:
        return "skip", NO_DECODE_NOTE

    if fmt.family in ("document", "sheet"):
        return _deep_document(path, fmt)

    if fmt.key == "svg":
        import xml.etree.ElementTree as ET
        try:
            ET.parse(path)
            return "", "XML 结构完整"
        except Exception as exc:                      # noqa: BLE001
            return f"XML 解析失败：{exc}", ""

    if fmt.key not in PILLOW_OK:
        return "skip", "该格式仅做签名校验"

    try:
        from PIL import Image
    except ImportError:
        return "skip", "未安装 Pillow"
    Image.MAX_IMAGE_PIXELS = None

    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            w, h = im.size
        return "", f"{w}×{h}"
    except Exception as exc:                           # noqa: BLE001
        name = type(exc).__name__
        if "Unidentified" in name:
            return "skip", "Pillow 无法识别（可能是变种编码）"
        return f"解码失败：{name}: {exc}", ""


def inspect(path: Path, deep: bool = False) -> Finding:
    head, tail, size = sniff.read_file(path)
    det = sniff.detect(head, tail, size, path)
    raw_suffix = path.suffix
    ext = raw_suffix.lower().lstrip(".")

    hints: list[str] = []
    if raw_suffix and raw_suffix != raw_suffix.lower():
        hints.append(f"扩展名大小写不规范（{raw_suffix}）")

    if size == 0:
        return Finding(path, size, ext, raw_suffix, "empty", None, 0.0, hints, "", "")

    if det.fmt is None:
        label, hint_key = det.hint if det.hint else ("未知二进制", "")
        # 套壳格式（docx/xlsx/pptx/odt...）的容器坏了，是"损坏"，不是"改名"。
        # 绝不能把 truncated.docx 改名为 truncated.zip ——那只是把问题藏起来。
        if hint_key == "zip" and ext in ZIP_FAMILY_EXTS:
            return Finding(
                path, size, ext, raw_suffix, "corrupt", None, det.confidence,
                [*hints, "ZIP 容器结构已损坏，已无法作为该文档打开"],
                f"残缺的 ZIP 套壳（原应为 .{ext}）", "",
            )

        # 认不出来时只报告"它可能是什么"，绝不据此改名——
        # 猜错一个扩展名的代价，比不猜大得多（.db 其实是 SQLite 就是典型）。
        verdict = "empty" if hint_key == "empty" else "unknown"
        if hint_key:
            hints.append("该格式规则尚未启用，可在 rules/ 中补一条")
        return Finding(
            path, size, ext, raw_suffix, verdict,
            None, det.confidence, hints,
            f"实为 {label}",
            target_ext="",
        )

    fmt = det.fmt
    verdict = "ok"
    target_ext = ""

    if fmt.key == "text":
        # 「内容是文本」这条线索很宽，必须结合扩展名判断才有意义：
        #   .dxf / .slide / .bin 这类自定义文本格式 → 正常，不是冒名
        #   图片/文档扩展名里装着文本           → 真冒名，必须报
        if not ext:
            return Finding(path, size, ext, raw_suffix, "ok", fmt, det.confidence,
                           [*hints, "无扩展名，内容确为文本"], "", "")
        if ext in fmt.exts:
            verdict = "ok"
        elif ext in ZIP_FAMILY_EXTS or ext in known_binary_exts():
            verdict = "rename"
            target_ext = fmt.canonical_ext
            hints.append(f".{ext} 与内容不符 → 建议 .{target_ext}")
        else:
            verdict = "ok"
            hints.append(f".{ext} 未收录，但内容确为文本，不算错配")
    elif not ext:
        verdict = "noext"
        target_ext = fmt.canonical_ext
        hints.append(f"无扩展名 → 建议 .{target_ext}")
    elif ext in fmt.exts:
        verdict = "ok"
    elif ext in fmt.loose:
        verdict = "ok"
        hints.append(f".{ext} 是该格式的兼容扩展名（如 WPS），未改名")
    else:
        verdict = "rename"
        target_ext = fmt.canonical_ext
        hints.append(f".{ext} 与内容不符 → 建议 .{target_ext}")

    detail = ""
    if deep:
        err, info = _deep(path, fmt)
        if err and err != "skip":
            verdict = "corrupt"
            hints.append(err)
        detail = info

    return Finding(path, size, ext, raw_suffix, verdict, fmt, det.confidence, hints, detail, target_ext)


def inspect_many(paths, recursive: bool = True, ext_filter=None, deep: bool = False,
                 progress=None, include_hidden: bool = False):
    results = []
    for i, p in enumerate(iter_files(paths, recursive, ext_filter, include_hidden), 1):
        if progress:
            progress(i, p)
        results.append(inspect(p, deep=deep))
    return results


# --------------------------------------------------------------------------
# 处置
# --------------------------------------------------------------------------
def _unique(target: Path) -> Path:
    if not target.exists():
        return target
    stem, suffix, parent = target.stem, target.suffix, target.parent
    n = 2
    while True:
        cand = parent / f"{stem}_{n}{suffix}"
        if not cand.exists():
            return cand
        n += 1


# 人闸阈值：同一环节连续失败这么多次就停。1 次可能是个别文件，2 次基本是系统性问题
# （权限、盘满、被占用）。继续跑只是把同一句报错重复一百遍。
MAX_CONSECUTIVE_FAILURES = 2


@dataclass
class FixResult:
    src: Path
    dst: Path
    action: str      # rename / copy
    ok: bool
    error: str = ""


@dataclass
class FixOutcome:
    results: list[FixResult] = field(default_factory=list)
    stopped: str = ""      # 非空表示被闸拦停，且原因在此

    @property
    def ok_count(self) -> int:
        return sum(1 for r in self.results if r.ok)

    @property
    def failed(self) -> list[FixResult]:
        return [r for r in self.results if not r.ok]


def apply_fixes(findings: list[Finding], mode: str = "rename", copy_to: str | None = None) -> FixOutcome:
    """mode: rename 原地改名 / copy 复制到 copy_to 目录（原文件不动）。

    装了人闸：同一环节连续失败 MAX_CONSECUTIVE_FAILURES 次即停，不在同一句报错上耗一百遍。
    """
    out = FixOutcome()
    consecutive = 0
    dest_dir = Path(copy_to).expanduser() if copy_to else None
    if dest_dir:
        dest_dir.mkdir(parents=True, exist_ok=True)

    for f in findings:
        if not f.needs_fix or not f.target_ext:
            continue
        if mode == "copy" and dest_dir:
            target = _unique(dest_dir / f"{f.path.stem}.{f.target_ext}")
            try:
                shutil.copy2(f.path, target)
                out.results.append(FixResult(f.path, target, "copy", True))
                consecutive = 0
            except Exception as exc:                   # noqa: BLE001
                out.results.append(FixResult(f.path, target, "copy", False, str(exc)))
                consecutive += 1
        else:
            target = _unique(f.path.with_name(f"{f.path.stem}.{f.target_ext}"))
            try:
                f.path.rename(target)
                out.results.append(FixResult(f.path, target, "rename", True))
                consecutive = 0
            except Exception as exc:                   # noqa: BLE001
                out.results.append(FixResult(f.path, target, "rename", False, str(exc)))
                consecutive += 1

        if consecutive >= MAX_CONSECUTIVE_FAILURES:
            done = len([r for r in out.results if r.ok])
            out.stopped = (
                f"同一环节连续失败 {consecutive} 次，已停手（已成功 {done} 个）。\n"
                f"  最后一条报错：{out.results[-1].error}\n"
                f"  两条备选：① 改用 --mode copy 另存到有写权限的目录；\n"
                f"            ② 先确认目标目录是否只读、或文件正被别的程序占着。"
            )
            break
    return out


def write_log(results: list[FixResult], log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps({
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "action": r.action,
                "ok": r.ok,
                "src": str(r.src),
                "dst": str(r.dst),
                "error": r.error,
            }, ensure_ascii=False) + "\n")


def to_dict(f: Finding) -> dict:
    return {
        "path": str(f.path),
        "size": f.size,
        "ext": f.ext,
        "declared": f.raw_suffix,
        "actual": f.fmt.key if f.fmt else None,
        "actual_label": f.fmt.label if f.fmt else "",
        "confidence": round(f.confidence, 2),
        "verdict": f.verdict,
        "verdict_label": VERDICT_LABEL.get(f.verdict, f.verdict),
        "target_ext": f.target_ext,
        "detail": f.detail,
        "hints": f.hints,
    }
