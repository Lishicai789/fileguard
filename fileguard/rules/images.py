"""图片格式规则。

每一条 = 一张身份证 + 一段验身逻辑（返回 0~1 的置信度）。
要加新图片格式，照抄一条改字节即可，主程序一行都不用动。
"""

from __future__ import annotations

import re

from ..sniff import Format, Probe, register

FAMILY = "image"

def _f(key, label, exts, mimes=(), canonical=None, loose=()) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes, family=FAMILY,
                  canonical=canonical, loose=loose)

# ==== 固定签名类 ==========================================================

PNG = _f("png", "PNG 图像", ("png", "apng"), ("image/png",))
JPEG = _f("jpeg", "JPEG 图像", ("jpg", "jpeg", "jpe", "jfif", "jif"), ("image/jpeg",), canonical="jpg")
GIF = _f("gif", "GIF 图像", ("gif",), ("image/gif",))
BMP = _f("bmp", "BMP 位图", ("bmp", "dib"), ("image/bmp",))
TIFF = _f("tiff", "TIFF 图像", ("tif", "tiff"), ("image/tiff",), canonical="tiff")
WEBP = _f("webp", "WebP 图像", ("webp",), ("image/webp",))
HEIC = _f("heic", "HEIC/HEIF 图像（苹果默认格式）", ("heic", "heif"), ("image/heic",))
AVIF = _f("avif", "AVIF 图像", ("avif",), ("image/avif",))
ICO = _f("ico", "ICO 图标", ("ico",), ("image/x-icon",))
CUR = _f("cur", "CUR 光标", ("cur",), ("image/x-icon",))
SVG = _f("svg", "SVG 矢量图", ("svg",), ("image/svg+xml",))
PSD = _f("psd", "Photoshop 文档", ("psd", "psb"), ("image/vnd.adobe.photoshop",))
JP2 = _f("jp2", "JPEG 2000 图像", ("jp2", "j2k", "jpf", "jpx", "jpm"), ("image/jp2",))
JXL = _f("jxl", "JPEG XL 图像", ("jxl",), ("image/jxl",))
DDS = _f("dds", "DirectDraw Surface 纹理", ("dds",), ("image/vnd-ms.dds",))
KTX = _f("ktx", "Khronos 纹理", ("ktx", "ktx2"), ("image/ktx",))
EXR = _f("exr", "OpenEXR 高动态范围图", ("exr",), ("image/x-exr",))
XCF = _f("xcf", "GIMP 工程文件", ("xcf",), ("image/x-xcf",))
QOI = _f("qoi", "QOI 图像", ("qoi",), ("image/qoi",))
PNM = _f("pnm", "Netpbm 图像（pbm/pgm/ppm/pam）", ("pnm", "pbm", "pgm", "ppm", "pam"), ("image/x-portable-pixmap",))
TGA = _f("tga", "TGA 真彩图像（无标准签名，启发式）", ("tga", "targa", "icb", "vda", "vst"), ("image/x-tga",))
CR2 = _f("cr2", "佳能 CR2 原始照片", ("cr2", "crw"), ("image/x-canon-cr2",))
RAF = _f("raf", "富士 RAF 原始照片", ("raf",), ("image/x-fuji-raf",))
RW2 = _f("rw2", "松下 RW2 原始照片", ("rw2",), ("image/x-panasonic-rw2",))
ORF = _f("orf", "奥林巴斯 ORF 原始照片", ("orf",), ("image/x-olympus-orf",))
X3F = _f("x3f", "适马 X3F 原始照片", ("x3f",), ("image/x-sigma-x3f",))


def _png(p: Probe) -> float:
    return 1.0 if p.startswith(b"\x89PNG\r\n\x1a\n") else 0.0


def _jpeg(p: Probe) -> float:
    if p.startswith(b"\xff\xd8\xff"):
        return 1.0
    # 少数设备写出 FFD8 后接非标准标记
    if p.startswith(b"\xff\xd8") and p.size > 100:
        return 0.6
    return 0.0


def _gif(p: Probe) -> float:
    return 1.0 if p.startswith(b"GIF87a", b"GIF89a") else 0.0


def _bmp(p: Probe) -> float:
    if not p.startswith(b"BM") or p.size < 26:
        return 0.0
    h = p.head
    # 文件头 6~10 字节是保留位，正常为 0
    if h[6:10] != b"\x00\x00\x00\x00":
        return 0.55
    # 2~6 字节是文件总长度，和真实大小对不上就降级（防止以 "BM" 开头的文本蒙混过关）
    declared = int.from_bytes(h[2:6], "little")
    if declared and abs(declared - p.size) > 16:
        return 0.4
    if not declared:
        # 少数编码器把长度写成 0，改用"像素数据偏移"作旁证
        offset = int.from_bytes(h[10:14], "little")
        return 0.9 if 26 <= offset <= p.size else 0.4
    return 1.0


def _tiff(p: Probe) -> float:
    return 1.0 if p.startswith(b"II*\x00", b"MM\x00*") else 0.0


def _webp(p: Probe) -> float:
    return 1.0 if p.riff(b"WEBP") else 0.0


_HEIF_BRANDS = {
    b"heic": HEIC, b"heix": HEIC, b"hevc": HEIC, b"hevx": HEIC,
    b"heim": HEIC, b"heis": HEIC, b"hevm": HEIC, b"hevs": HEIC,
}

_AVIF_BRANDS = {b"avif", b"avis"}

_HEIF_ANY = {b"mif1", b"msf1"}


def _heif(p: Probe) -> float:
    brand = p.ftyp_brand()
    if brand in _AVIF_BRANDS:
        return 0.0  # 交给 AVIF 那条
    if brand in _HEIF_BRANDS:
        return 1.0
    if brand in _HEIF_ANY:
        return 0.7
    return 0.0


def _avif(p: Probe) -> float:
    return 1.0 if p.ftyp_brand() in _AVIF_BRANDS else 0.0


def _ico(p: Probe) -> float:
    if p.head[0:4] == b"\x00\x00\x01\x00":
        return 1.0 if 1 <= p.head[4] <= 255 else 0.8
    return 0.0


def _cur(p: Probe) -> float:
    return 1.0 if p.head[0:4] == b"\x00\x00\x02\x00" else 0.0


_SVG_RE = re.compile(r"<svg[\s>]", re.IGNORECASE)


def _svg(p: Probe) -> float:
    text = p.text_head(2048)
    if not text:
        return 0.0
    head = text.lstrip("\ufeff \t\r\n")
    if not head.lower().startswith(("<", "<?xml", "<!--", "<!doctype")):
        return 0.0
    if "<html" in head[:400].lower() or "<!doctype html" in head[:200].lower():
        return 0.0
    if _SVG_RE.search(text):
        return 1.0
    return 0.0


def _psd(p: Probe) -> float:
    return 1.0 if p.startswith(b"8BPS") else 0.0


def _jp2(p: Probe) -> float:
    if p.startswith(b"\x00\x00\x00\x0cjP  \r\n\x87\n"):
        return 1.0
    if p.startswith(b"\xff\x4f\xff\x51"):
        return 0.9
    return 0.0


def _jxl(p: Probe) -> float:
    if p.startswith(b"\x00\x00\x00\x0cJXL \r\n\x87\n"):
        return 1.0
    if p.startswith(b"\xff\x0a"):
        return 0.9
    return 0.0


def _dds(p: Probe) -> float:
    return 1.0 if p.startswith(b"DDS ") else 0.0


def _ktx(p: Probe) -> float:
    return 1.0 if p.startswith(b"\xabKTX 11\xbb\r\n\x1a\n", b"\xabKTX 20\xbb\r\n\x1a\n") else 0.0


def _exr(p: Probe) -> float:
    return 1.0 if p.startswith(b"v/1\x01") else 0.0


def _xcf(p: Probe) -> float:
    return 1.0 if p.startswith(b"gimp xcf") else 0.0


def _qoi(p: Probe) -> float:
    return 1.0 if p.startswith(b"qoif") else 0.0


_PNM_MAGIC = (b"P1", b"P2", b"P3", b"P4", b"P5", b"P6", b"P7")


def _pnm(p: Probe) -> float:
    if p.head[:2] in _PNM_MAGIC and p.head[2:3] in (b" ", b"\t", b"\r", b"\n"):
        return 0.95 if p.head[:2] != b"P7" else 0.85
    return 0.0


_TGA_TYPES = {1, 2, 3, 9, 10, 11}
_TGA_DEPTHS = {8, 15, 16, 24, 32}
_TGA_EXTS = {"tga", "targa", "icb", "vda", "vst"}


def _tga(p: Probe) -> float:
    """TGA 没有魔数，只能靠头部结构猜。仅当扩展名也指向 TGA 时才启用，避免误伤。"""
    if p.ext not in _TGA_EXTS or p.size < 18:
        return 0.0
    h = p.head
    if h[1] not in _TGA_TYPES or h[16] not in _TGA_DEPTHS:
        return 0.0
    return 0.6


def _cr2(p: Probe) -> float:
    if p.startswith(b"II*\x00") and p.head[8:10] == b"CR":
        return 1.0
    return 0.0


def _raf(p: Probe) -> float:
    return 1.0 if p.startswith(b"FUJIFILMCCD-RAW") else 0.0


def _rw2(p: Probe) -> float:
    return 1.0 if p.startswith(b"IIU\x00") else 0.0


def _orf(p: Probe) -> float:
    return 1.0 if p.startswith(b"IIRO", b"IIRS", b"MMOR") else 0.0


def _x3f(p: Probe) -> float:
    return 1.0 if p.startswith(b"FOVb") else 0.0


# ==== 挂牌 ================================================================
# priority 只在置信度打平时用来分胜负：越特殊的格式优先级越高。
register(PNG, _png, priority=10)
register(JPEG, _jpeg, priority=10)
register(GIF, _gif, priority=10)
register(BMP, _bmp, priority=5)
register(WEBP, _webp, priority=10)
register(HEIC, _heif, priority=8)
register(AVIF, _avif, priority=9)
register(ICO, _ico, priority=7)
register(CUR, _cur, priority=7)
register(SVG, _svg, priority=6)
register(PSD, _psd, priority=10)
register(JP2, _jp2, priority=10)
register(JXL, _jxl, priority=10)
register(DDS, _dds, priority=10)
register(KTX, _ktx, priority=10)
register(EXR, _exr, priority=10)
register(XCF, _xcf, priority=10)
register(QOI, _qoi, priority=10)
register(PNM, _pnm, priority=9)
register(TGA, _tga, priority=1)
register(CR2, _cr2, priority=11)
register(RAF, _raf, priority=11)
register(RW2, _rw2, priority=11)
register(ORF, _orf, priority=11)
register(X3F, _x3f, priority=11)
# TIFF 最后登记、优先级最低：所有 TIFF 系（CR2/NEF/DNG/ARW）都基于它，
# 让更具体的规则先赢，TIFF 当兜底。
register(TIFF, _tiff, priority=2)
