"""文件签名嗅探引擎。

核心思想：不信任扩展名，只信任文件开头那几个字节（magic bytes）。
规则模块（rules/*.py）只管"报案"，这里负责"审判"——谁的置信度最高谁说了算。
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# 读多少文件头。4096 对绝大多数格式够用，但 ISO9660 的签名在 0x8001（32769）处，
# 4KB 窗口永远看不到它——那等于 ISO 规则形同虚设。所以窗口要开到这里。
HEAD_SIZE = 32784       # 32KB + 16，刚好覆盖 0x8001 往后 5 字节
TAIL_SIZE = 4096


@dataclass(frozen=True)
class Format:
    """一种文件格式的身份证。"""

    key: str                      # 内部标识，如 "png"
    label: str                    # 人类可读名，如 "PNG 图像"
    exts: tuple[str, ...]         # 合法的扩展名（小写、不带点）
    mimes: tuple[str, ...] = ()
    family: str = "image"         # 家族：image / document / sheet / text / font / design / media / archive
    canonical: str | None = None  # 改名时使用的首选扩展名，默认取 exts[0]
    loose: tuple[str, ...] = ()   # 兼容扩展名：认它，但不据此判错配（如 .wps 里是真 Word 二进制）

    @property
    def canonical_ext(self) -> str:
        return self.canonical or self.exts[0]


@dataclass
class Probe:
    """交给规则模块的现场证据。"""

    head: bytes
    tail: bytes
    size: int
    path: Path

    @property
    def ext(self) -> str:
        return self.path.suffix.lower().lstrip(".")

    def startswith(self, *prefixes: bytes) -> bool:
        return any(self.head.startswith(p) for p in prefixes)

    def at(self, offset: int, data: bytes) -> bool:
        return self.head[offset:offset + len(data)] == data

    def riff(self, kind: bytes) -> bool:
        """RIFF 容器：RIFF????KIND"""
        return self.head[0:4] == b"RIFF" and self.head[8:12] == kind

    def ftyp_brand(self) -> bytes:
        """ISO BMFF：????ftypBRAND"""
        if self.head[4:8] == b"ftyp":
            return self.head[8:12]
        return b""

    def text_head(self, limit: int = HEAD_SIZE) -> str:
        return _decode_text(self.head[:limit])


Detector = Callable[[Probe], float]


@dataclass
class _Entry:
    fmt: Format
    detect: Detector
    priority: int = 0


_ENTRIES: list[_Entry] = []
_REGISTERED_KEYS: dict[str, Format] = {}
_STATE: dict[str, bool] = {"loaded": False}


def register(fmt: Format, detect: Detector, priority: int = 0) -> None:
    """规则模块用这个函数挂牌营业。"""
    _ENTRIES.append(_Entry(fmt=fmt, detect=detect, priority=priority))
    _REGISTERED_KEYS[fmt.key] = fmt


def register_many(items: list[tuple[Format, Detector, int]]) -> None:
    for fmt, detect, priority in items:
        register(fmt, detect, priority)


def load_rules(package: str = "fileguard.rules") -> int:
    """自动发现规则模块：rules/ 下非下划线开头的 .py 全部加载。

    想加新格式？往 rules/ 里丢一个文件就行，不用改任何主程序。
    """
    pkg = importlib.import_module(package)
    count = 0
    for mod in pkgutil.iter_modules(pkg.__path__):
        if mod.name.startswith("_"):
            continue
        importlib.import_module(f"{package}.{mod.name}")
        count += 1
    _STATE["loaded"] = True
    return count


def formats() -> list[Format]:
    if not _STATE["loaded"]:
        load_rules()
    return sorted(_REGISTERED_KEYS.values(), key=lambda f: (f.family, f.key))


def get_format(key: str) -> Format | None:
    """按 key 或任一合法扩展名查格式。"""
    if not _STATE["loaded"]:
        load_rules()
    k = key.lower().lstrip(".")
    if k in _REGISTERED_KEYS:
        return _REGISTERED_KEYS[k]
    for fmt in _REGISTERED_KEYS.values():
        if k in fmt.exts:
            return fmt
    return None


# --------------------------------------------------------------------------
# 旁证：认得出、但当前没有装规则的格式。它们永远不参与"谁说了算"，
# 只在判定失败时给一句人话提示，告诉你该去启用哪条规则。
# --------------------------------------------------------------------------
_HINTS: list[tuple[bytes, int, str, str]] = [
    (b"%PDF-", 0, "PDF 文档", "pdf"),
    (b"PK\x03\x04", 0, "ZIP 容器（可能是 docx/xlsx/pptx/epub/jar）", "zip"),
    (b"Rar!\x1a\x07", 0, "RAR 压缩包", "rar"),
    (b"7z\xbc\xaf\x27\x1c", 0, "7-Zip 压缩包", "7z"),
    (b"\x1f\x8b", 0, "GZIP 压缩数据", "gz"),
    (b"\xfd7zXZ\x00", 0, "XZ 压缩数据", "xz"),
    (b"BZh", 0, "BZIP2 压缩数据", "bz2"),
    (b"SQLite format 3\x00", 0, "SQLite 数据库", "sqlite"),
    (b"\x7fELF", 0, "ELF 可执行文件", "elf"),
    (b"MZ", 0, "Windows PE 可执行文件", "exe"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", 0, "OLE2 复合文档（老版 doc/xls/ppt）", "ole2"),
    (b"ID3", 0, "MP3 音频（含 ID3 标签）", "mp3"),
    (b"fLaC", 0, "FLAC 无损音频", "flac"),
    (b"OggS", 0, "Ogg 容器（ogg/opus/oga）", "ogg"),
    (b"\x1aE\xdf\xa3", 0, "Matroska 容器（mkv/webm）", "mkv"),
    (b"#!AMR", 0, "AMR 音频", "amr"),
    (b"\x00\x00\x01\xba", 0, "MPEG-PS 视频", "mpg"),
    (b"{\\rtf", 0, "RTF 富文本", "rtf"),
    (b"<!DOCTYPE html", 0, "HTML 网页", "html"),
    (b"<?php", 0, "PHP 源码", "php"),
]


def hint_for(head: bytes) -> tuple[str, str] | None:
    """返回 (人话, 建议格式key)，认不出返回 None。"""
    for magic, offset, label, key in _HINTS:
        if head[offset:offset + len(magic)] == magic:
            return label, key
    if looks_like_text(head):
        return "纯文本 / 代码", "txt"
    if not head:
        return "空文件（0 字节）", "empty"
    return None


def _decode_text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


_TEXT_CTRL = bytes(range(0, 9)) + bytes(range(14, 32))


def looks_like_text(head: bytes) -> bool:
    if not head:
        return False
    if head.startswith((b"\xff\xfe", b"\xfe\xff", b"PK\x03\x04", b"\x1f\x8b")):
        return False
    sample = head[:2048]
    # 控制字符过多 → 二进制（保留 \t \n \r，它们不在此列）
    if sum(1 for b in sample if b in _TEXT_CTRL) > len(sample) * 0.02:
        return False
    # 用"替换字符"比例判断能否当文字读，避免样本正好截断在多字节字符中间而误判
    for enc in ("utf-8", "gb18030"):
        try:
            text = sample.decode(enc, errors="replace")
        except LookupError:
            continue
        if text.count("\ufffd") / max(1, len(text)) < 0.01:
            return True
    return False


# --------------------------------------------------------------------------
# 审判
# --------------------------------------------------------------------------
@dataclass
class Detection:
    fmt: Format | None
    confidence: float
    hint: tuple[str, str] | None = None


def read_file(path: Path) -> tuple[bytes, bytes, int]:
    size = path.stat().st_size
    with path.open("rb") as fh:
        head = fh.read(HEAD_SIZE)
        tail = b""
        if size > HEAD_SIZE:
            fh.seek(max(0, size - TAIL_SIZE))
            tail = fh.read(TAIL_SIZE)
        else:
            tail = head
    return head, tail, size


def detect(head: bytes, tail: bytes, size: int, path: Path) -> Detection:
    if not _STATE["loaded"]:
        load_rules()
    probe = Probe(head=head, tail=tail, size=size, path=path)

    best: _Entry | None = None
    best_score = 0.0
    for entry in _ENTRIES:
        try:
            score = entry.detect(probe)
        except Exception:  # noqa: BLE001 —— 探测边界，单条规则崩溃不许拖垮整轮体检
            score = 0.0
        if score <= 0:
            continue
        if score > best_score or (score == best_score and best and entry.priority > best.priority) or best is None:
            best, best_score = entry, score

    if best is not None and best_score >= 0.5:
        return Detection(fmt=best.fmt, confidence=best_score)
    return Detection(fmt=None, confidence=0.0, hint=hint_for(head))


def detect_path(path: Path) -> Detection:
    head, tail, size = read_file(path)
    return detect(head, tail, size, path)
