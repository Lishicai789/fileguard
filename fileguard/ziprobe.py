"""ZIP 内部清单读取（只读中央目录，不解压，大文件也很快）。

docx / xlsx / pptx / odt / ods / epub / jar 全都是「ZIP 套壳」，
想知道壳里装的是什么，就看清单里有没有那几个标志性文件。
"""

from __future__ import annotations

import zipfile
from pathlib import Path

_cache: dict[str, frozenset[str] | None] = {}
_CACHE_LIMIT = 8


def names(path: Path) -> frozenset[str] | None:
    """返回 ZIP 内文件清单；不是合法 ZIP 返回 None。"""
    key = str(path)
    if key in _cache:
        return _cache[key]

    result: frozenset[str] | None
    try:
        with zipfile.ZipFile(path) as zf:
            result = frozenset(zf.namelist())
    except (zipfile.BadZipFile, OSError, ValueError, EOFError):
        result = None

    if len(_cache) >= _CACHE_LIMIT:
        _cache.clear()
    _cache[key] = result
    return result


def read_small(path: Path, member: str, limit: int = 4096) -> bytes:
    """读 ZIP 内一个小文件（如 mimetype），失败返回空。"""
    try:
        with zipfile.ZipFile(path) as zf, zf.open(member) as fh:
            return fh.read(limit)
    except (KeyError, zipfile.BadZipFile, OSError, ValueError, RuntimeError):
        return b""
