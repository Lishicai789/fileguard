"""【可选扩展包 · 大生态】压缩包 / 镜像规则。

签名都很老实，唯一例外是 TAR——它在第 257 字节处写 "ustar"，
前 257 字节是文件名等元数据，得跳到那儿去验。
"""

from __future__ import annotations

from ..sniff import Format, Probe, register

FAMILY = "archive"


def _f(key, label, exts, mimes=(), canonical=None) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes,
                  family=FAMILY, canonical=canonical)


RAR = _f("rar", "RAR 压缩包", ("rar",), ("application/vnd.rar",))
SEVENZ = _f("7z", "7-Zip 压缩包", ("7z",), ("application/x-7z-compressed",))
TAR = _f("tar", "TAR 归档", ("tar",), ("application/x-tar",))
GZ = _f("gz", "GZIP 压缩", ("gz", "tgz"), ("application/gzip",), canonical="gz")
BZ2 = _f("bz2", "BZIP2 压缩", ("bz2", "tbz2"), ("application/x-bzip2",), canonical="bz2")
XZ = _f("xz", "XZ 压缩", ("xz", "txz"), ("application/x-xz",), canonical="xz")
ZST = _f("zst", "Zstandard 压缩", ("zst", "zstd"), ("application/zstd",), canonical="zst")
CAB = _f("cab", "Windows  cabinet 压缩包", ("cab",), ("application/vnd.ms-cab-compressed",))
ISO = _f("iso", "光盘镜像（iso）", ("iso",), ("application/x-iso9660-image",))


def _rar(p: Probe) -> float:
    return 1.0 if p.startswith(b"Rar!\x1a\x07") else 0.0


def _7z(p: Probe) -> float:
    return 1.0 if p.startswith(b"7z\xbc\xaf\x27\x1c") else 0.0


def _tar(p: Probe) -> float:
    return 1.0 if p.head[257:262] == b"ustar" else 0.0


def _gz(p: Probe) -> float:
    return 1.0 if p.startswith(b"\x1f\x8b") else 0.0


def _bz2(p: Probe) -> float:
    return 1.0 if p.startswith(b"BZh") else 0.0


def _xz(p: Probe) -> float:
    return 1.0 if p.startswith(b"\xfd7zXZ\x00") else 0.0


def _zst(p: Probe) -> float:
    if p.startswith(b"\x28\xb5\x2f\xfd"):
        return 1.0
    # 可跳帧格式：0x184D2A50~5F。只有两三个有效字节，必须扩展名也指向 zst
    if p.ext in ZST.exts and len(p.head) >= 4 \
            and p.head[1:4] == b"\x2a\x4d\x18" and 0x50 <= p.head[0] <= 0x5F:
        return 0.9
    return 0.0


def _cab(p: Probe) -> float:
    return 1.0 if p.startswith(b"MSCF") else 0.0


def _iso(p: Probe) -> float:
    # ISO9660 在 0x8001 处写 CD001；读不到说明头 32KB 不够
    return 1.0 if p.head[0x8001:0x8006] == b"CD001" else 0.0


register(RAR, _rar, priority=11)
register(SEVENZ, _7z, priority=11)
register(TAR, _tar, priority=10)
register(GZ, _gz, priority=10)
register(BZ2, _bz2, priority=10)
register(XZ, _xz, priority=11)
register(ZST, _zst, priority=11)
register(CAB, _cab, priority=11)
register(ISO, _iso, priority=10)
