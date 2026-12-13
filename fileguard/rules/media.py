"""【可选扩展包 · 大生态】音视频规则。

本文件不随主程序启用，只有把所在文件夹放进 `packs/` 后才会被加载。
注意：扩展包内的模块一律使用**绝对导入**（from ..sniff import ...），
这样无论放在 packs/ 还是 rules/ 下都能正常工作，文件夹叫中文名也不影响。
"""

from __future__ import annotations

from ..sniff import Format, Probe, register

FAMILY = "media"


def _f(key, label, exts, mimes=(), canonical=None) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes,
                  family=FAMILY, canonical=canonical)


# ---------------- 音频 ----------------
MP3 = _f("mp3", "MP3 音频", ("mp3",), ("audio/mpeg",))
FLAC = _f("flac", "FLAC 无损音频", ("flac",), ("audio/flac",))
WAV = _f("wav", "WAV 音频", ("wav",), ("audio/wav",))
OGG = _f("ogg", "Ogg 音频（ogg/opus/oga）", ("ogg", "oga", "opus"), ("audio/ogg",), canonical="ogg")
M4A = _f("m4a", "M4A 音频（AAC）", ("m4a", "m4b", "m4r"), ("audio/mp4",), canonical="m4a")
AAC = _f("aac", "AAC 裸流音频", ("aac", "adts"), ("audio/aac",), canonical="aac")
WMA = _f("wma", "WMA 音频", ("wma",), ("audio/x-ms-wma",))
AMR = _f("amr", "AMR 语音（手机录音）", ("amr",), ("audio/amr",))
MIDI = _f("midi", "MIDI 音乐", ("mid", "midi", "kar"), ("audio/midi",), canonical="mid")
AIFF = _f("aiff", "AIFF 音频", ("aiff", "aif", "aifc"), ("audio/aiff",), canonical="aiff")

# ---------------- 视频 ----------------
MP4 = _f("mp4", "MP4 视频", ("mp4", "m4v", "f4v"), ("video/mp4",), canonical="mp4")
MOV = _f("mov", "QuickTime 视频（mov）", ("mov", "qt"), ("video/quicktime",), canonical="mov")
MKV = _f("mkv", "Matroska 视频（mkv）", ("mkv", "mka", "mk3d"), ("video/x-matroska",), canonical="mkv")
WEBM = _f("webm", "WebM 视频", ("webm",), ("video/webm",))
AVI = _f("avi", "AVI 视频", ("avi",), ("video/x-msvideo",))
WMV = _f("wmv", "WMV 视频", ("wmv",), ("video/x-ms-wmv",))
FLV = _f("flv", "FLV 视频（网页直播）", ("flv", "f4v"), ("video/x-flv",))
MPG = _f("mpg", "MPEG 视频（mpg/mpeg/vob）", ("mpg", "mpeg", "vob"), ("video/mpeg",), canonical="mpg")
_3GP = _f("3gp", "3GP 手机视频", ("3gp", "3g2"), ("video/3gpp",), canonical="3gp")

_ASF = bytes.fromhex("3026b2758e66cf11a6d900aa0062ce6c")

_MP4_BRANDS = {
    b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42",
    b"avc1", b"dash", b"M4V ", b"MSNV", b"mmp4", b"F4V ",
}


def _mp3(p: Probe) -> float:
    if p.startswith(b"ID3"):
        return 1.0
    # 无标签的裸 MP3：帧同步 11 位全 1
    if len(p.head) >= 2 and p.head[0] == 0xFF and (p.head[1] & 0xE0) == 0xE0:
        return 0.85
    return 0.0


def _flac(p: Probe) -> float:
    return 1.0 if p.startswith(b"fLaC") else 0.0


def _wav(p: Probe) -> float:
    return 1.0 if p.riff(b"WAVE") else 0.0


def _ogg(p: Probe) -> float:
    return 1.0 if p.startswith(b"OggS") else 0.0


def _m4a(p: Probe) -> float:
    return 1.0 if p.ftyp_brand() in (b"M4A ", b"M4B ", b"M4P ") else 0.0


def _aac(p: Probe) -> float:
    if p.startswith(b"ADIF"):
        return 1.0
    if len(p.head) >= 2 and p.head[0] == 0xFF and (p.head[1] & 0xF6) == 0xF0:
        return 0.8
    return 0.0


def _asf(p: Probe) -> float:
    return 1.0 if p.head.startswith(_ASF) else 0.0


def _amr(p: Probe) -> float:
    return 1.0 if p.startswith(b"#!AMR") else 0.0


def _midi(p: Probe) -> float:
    return 1.0 if p.startswith(b"MThd") else 0.0


def _aiff(p: Probe) -> float:
    return 1.0 if p.head[0:4] == b"FORM" and p.head[8:12] in (b"AIFF", b"AIFC") else 0.0


def _mp4(p: Probe) -> float:
    return 1.0 if p.ftyp_brand() in _MP4_BRANDS else 0.0


def _mov(p: Probe) -> float:
    return 1.0 if p.ftyp_brand() in (b"qt  ",) else 0.0


def _3gp(p: Probe) -> float:
    return 1.0 if p.ftyp_brand()[0:3] == b"3gp" or p.ftyp_brand() == b"3gs " else 0.0


def _mkv(p: Probe) -> float:
    if not p.head.startswith(b"\x1aE\xdf\xa3"):
        return 0.0
    return 1.0 if b"matroska" in p.head[:4096] else 0.0


def _webm(p: Probe) -> float:
    if not p.head.startswith(b"\x1aE\xdf\xa3"):
        return 0.0
    return 1.0 if b"webm" in p.head[:4096] else 0.0


def _avi(p: Probe) -> float:
    return 1.0 if p.riff(b"AVI ") else 0.0


def _flv(p: Probe) -> float:
    return 1.0 if p.startswith(b"FLV\x01") else 0.0


def _mpg(p: Probe) -> float:
    return 1.0 if p.head.startswith((b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3")) else 0.0


register(MP3, _mp3, priority=8)
register(FLAC, _flac, priority=11)
register(WAV, _wav, priority=11)
register(OGG, _ogg, priority=11)
register(M4A, _m4a, priority=12)
register(AAC, _aac, priority=6)
register(WMA, _asf, priority=11)
register(AMR, _amr, priority=11)
register(MIDI, _midi, priority=11)
register(AIFF, _aiff, priority=11)

register(MP4, _mp4, priority=12)
register(MOV, _mov, priority=12)
register(_3GP, _3gp, priority=12)
register(MKV, _mkv, priority=11)
register(WEBM, _webm, priority=11)
register(AVI, _avi, priority=11)
register(WMV, _asf, priority=10)
register(FLV, _flv, priority=11)
register(MPG, _mpg, priority=10)
