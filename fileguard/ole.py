"""极简 OLE2（复合文档）目录解析器，零依赖。

为什么需要它：.doc / .xls / .ppt / .msg 四兄弟的"脸"长得一模一样，开头都是
D0CF11E0A1B11AE1。想知道到底是哪个，只能进它的目录表里看有没有
WordDocument / Workbook / PowerPoint Document 这些内部流。

只读目录，不碰数据流，几十毫秒就能出结果。
"""

from __future__ import annotations

from pathlib import Path

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

_FREESECT = 0xFFFFFFFF
_ENDOFCHAIN = 0xFFFFFFFE
_FATSECT = 0xFFFFFFFD
_DIFSECT = 0xFFFFFFFC

# 同一文件在一次扫描里会被多条规则问到，缓存一下免得反复解析
_cache: dict[str, tuple[str, ...]] = {}
_CACHE_LIMIT = 8


class OleError(Exception):
    """不是合法 OLE2，或结构损坏。"""


def is_ole(head: bytes) -> bool:
    return head.startswith(MAGIC)


def _sector(fh, sid: int, size: int) -> bytes:
    fh.seek((sid + 1) * size)
    return fh.read(size)


def stream_names(path: Path) -> tuple[str, ...]:
    """返回目录里所有条目名（含 storage 与 stream）。失败抛 OleError。"""
    key = str(path)
    if key in _cache:
        return _cache[key]

    with path.open("rb") as fh:
        header = fh.read(512)
        if not is_ole(header):
            raise OleError("不是 OLE2 复合文档")
        if len(header) < 512:
            raise OleError("文件头不完整")

        shift = int.from_bytes(header[30:32], "little")
        if not 7 <= shift <= 16:
            raise OleError(f"扇区大小异常（shift={shift}）")
        size = 1 << shift

        n_fat = int.from_bytes(header[44:48], "little")
        dir_start = int.from_bytes(header[48:52], "little")
        difat_start = int.from_bytes(header[68:72], "little")

        # 头部自带 109 个 FAT 扇区号，不够就顺着 DIFAT 链继续找
        fat_sectors = []
        for i in range(109):
            sid = int.from_bytes(header[76 + i * 4: 80 + i * 4], "little")
            if sid < _DIFSECT:
                fat_sectors.append(sid)
        fat_sectors = fat_sectors[:n_fat] if n_fat else fat_sectors

        sid, guard = difat_start, 0
        while len(fat_sectors) < n_fat and sid < _DIFSECT and guard < 1024:
            guard += 1
            data = _sector(fh, sid, size)
            if len(data) < size:
                break
            entries = [int.from_bytes(data[i * 4: i * 4 + 4], "little") for i in range(size // 4)]
            for e in entries[:-1]:
                if e < _DIFSECT and len(fat_sectors) < n_fat:
                    fat_sectors.append(e)
            sid = entries[-1]

        fat: list[int] = []
        for s in fat_sectors:
            data = _sector(fh, s, size)
            fat.extend(int.from_bytes(data[i * 4: i * 4 + 4], "little") for i in range(len(data) // 4))

        names: list[str] = []
        sid, guard = dir_start, 0
        while sid < _DIFSECT and guard < 8192:
            guard += 1
            data = _sector(fh, sid, size)
            if not data:
                break
            for i in range(len(data) // 128):
                entry = data[i * 128: (i + 1) * 128]
                name_len = int.from_bytes(entry[64:66], "little")
                kind = entry[66]
                if kind in (1, 2, 5) and 2 <= name_len <= 64:
                    raw = entry[: max(0, name_len - 2)]
                    names.append(raw.decode("utf-16-le", errors="replace"))
            if sid >= len(fat):
                break
            sid = fat[sid]

    out = tuple(names)
    if not out:
        raise OleError("目录为空或已损坏")
    if len(_cache) >= _CACHE_LIMIT:
        _cache.clear()
    _cache[key] = out
    return out
