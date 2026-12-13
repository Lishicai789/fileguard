"""生成 A/B 档与可选扩展包（C 档）的样本，用来验证判定是否如预期。

用法：
    python tests/make_more_samples.py            # 生成到 tests/_samples_more
    python -m fileguard scan tests/_samples_more --deep
    python -m fileguard packs enable 大生态       # 再扫一次，验证 C 档
"""

from __future__ import annotations

import shutil
import struct
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from make_doc_samples import ole_with_stream

ROOT = Path(__file__).parent / "_samples_more"
PACK = Path(__file__).parent.parent / "可选扩展包" / "大生态"


def _zip(path: Path, members: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)


def _pad(data: bytes, size: int = 2048) -> bytes:
    return data + b"\x00" * max(0, size - len(data))


def build(root: Path = ROOT) -> Path:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)

    # ---------- A 档：办公周边 ----------
    # .wps 里其实是 Word 二进制 → 应判「正常（兼容扩展名）」，不催改名
    (root / "ok_wps_is_doc.wps").write_bytes(ole_with_stream("WordDocument"))
    # 真正的 Microsoft Works 文档
    (root / "ok_works.wps").write_bytes(ole_with_stream("CONTENTS"))
    (root / "ok_access.mdb").write_bytes(_pad(b"\x00\x01\x00\x00Standard Jet DB", 2048))
    (root / "ok_access.accdb").write_bytes(_pad(b"\x00\x01\x00\x00Standard ACE DB", 2048))
    (root / "ok_visio.vsd").write_bytes(ole_with_stream("VisioDocument"))
    _zip(root / "ok_visio.vsdx", {"visio/document.xml": b"<VisioDocument/>"})
    (root / "ok_note.one").write_bytes(
        _pad(bytes.fromhex("e4525c7b8cd8a74daeb15378d02996d3")))
    _zip(root / "ok_xps.xps", {"FixedDocSeq.fdseq": b"<FixedDocumentSequence/>"})
    (root / "ok_outlook.pst").write_bytes(_pad(b"!BDN"))
    (root / "ok_mail.eml").write_text(
        "From: a@b.com\nTo: c@d.com\nSubject: 测试邮件\nMIME-Version: 1.0\n\n正文\n",
        encoding="utf-8")
    mobi = bytearray(2048)
    mobi[60:68] = b"BOOKMOBI"
    (root / "ok_kindle.mobi").write_bytes(bytes(mobi))
    (root / "ok_fb2.fb2").write_text(
        '<?xml version="1.0"?><FictionBook><body/></FictionBook>', encoding="utf-8")
    _zip(root / "ok_comic.cbz", {f"p{i}.jpg": b"\xff\xd8\xff" for i in range(6)})
    (root / "ok_scan.djvu").write_bytes(_pad(b"AT&TFORM" + b"\x00" * 4 + b"DJVU"))
    (root / "ok_help.chm").write_bytes(_pad(b"ITSF" + b"\x00" * 4))
    _zip(root / "ok_pages.pages", {"index.apxl": b"<apxl/>"})
    (root / "ok_paper.caj").write_bytes(_pad(b"CAJ\x00" + b"\x00" * 8))
    (root / "ok_paper_kdh.kdh").write_bytes(_pad(b"KDH " + b"\x00" * 8))
    # ★ 改了后缀的 PDF：应被提示「实为 PDF，建议 .pdf」
    (root / "lie_pdf_as_caj.caj").write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n")
    (root / "ok_calendar.ics").write_text(
        "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nSUMMARY:评审\nEND:VEVENT\nEND:VCALENDAR\n",
        encoding="utf-8")
    (root / "ok_card.vcf").write_text("BEGIN:VCARD\nVERSION:3.0\nFN:张三\nEND:VCARD\n", encoding="utf-8")

    # ---------- B 档：字体与设计 ----------
    (root / "ok_font.ttf").write_bytes(_pad(b"\x00\x01\x00\x00" + b"\x00" * 60))
    (root / "ok_font.otf").write_bytes(_pad(b"OTTO" + b"\x00" * 60))
    (root / "ok_font.woff2").write_bytes(_pad(b"wOF2" + b"\x00" * 60))
    (root / "ok_font.ttc").write_bytes(_pad(b"ttcf" + b"\x00" * 60))
    # .ai 本质是 PDF：不该被劝着改成 .pdf
    (root / "ok_art.ai").write_bytes(b"%PDF-1.5\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n")
    (root / "ok_art.eps").write_bytes(b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 100 100\n")
    (root / "ok_art.indd").write_bytes(
        _pad(bytes.fromhex("0606edf5d81d46e5bd31efe7fe74b71dca") + b"\x00" * 8))
    _zip(root / "ok_ui.sketch", {"document.json": b"{}", "meta.json": b"{}"})
    _zip(root / "ok_mind.xmind", {"content.json": b"[]"})
    (root / "ok_notes.enex").write_text(
        '<?xml version="1.0"?>\n<!DOCTYPE en-export SYSTEM "en-export.dtd">\n<en-export/>\n',
        encoding="utf-8")

    # ---------- 冒名者 ----------
    (root / "lie_flac_as_mp3.mp3").write_bytes(_pad(b"fLaC" + b"\x00" * 60))
    (root / "lie_ttf_as_otf.otf").write_bytes(_pad(b"\x00\x01\x00\x00" + b"\x00" * 60))
    # 反向情形：真 Project 文件被改名成 .doc（错配路径曾经是空的）
    (root / "lie_mpp_as_doc.doc").write_bytes(ole_with_stream("TBkndTask"))

    # ---------- C 档样本放进扩展包目录（启用后才认得） ----------
    c = root / "_C档样本"
    c.mkdir()
    (c / "ok_song.mp3").write_bytes(_pad(b"ID3\x03\x00\x00\x00" + b"\x00" * 60))
    (c / "ok_lossless.flac").write_bytes(_pad(b"fLaC" + b"\x00" * 60))
    (c / "ok_audio.wav").write_bytes(_pad(b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 40))
    (c / "ok_voice.ogg").write_bytes(_pad(b"OggS" + b"\x00" * 60))
    (c / "ok_movie.mp4").write_bytes(_pad(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 40))
    (c / "ok_movie.mkv").write_bytes(_pad(b"\x1aE\xdf\xa3" + b"matroska" + b"\x00" * 40))
    (c / "ok_pack.rar").write_bytes(_pad(b"Rar!\x1a\x07\x00" + b"\x00" * 40))
    (c / "ok_pack.7z").write_bytes(_pad(b"7z\xbc\xaf\x27\x1c" + b"\x00" * 40))
    tar = bytearray(2048)
    tar[257:262] = b"ustar"
    (c / "ok_pack.tar").write_bytes(bytes(tar))
    (c / "ok_pack.gz").write_bytes(_pad(b"\x1f\x8b\x08" + b"\x00" * 40))
    (c / "ok_drawing.dwg").write_bytes(_pad(b"AC1032" + b"\x00" * 40))
    faces = 2
    stl = bytearray(b"\x00" * 80)
    stl += struct.pack("<I", faces)
    stl += b"\x00" * (faces * 50)
    (c / "ok_model.stl").write_bytes(bytes(stl))
    (c / "ok_model.glb").write_bytes(_pad(b"glTF\x02\x00\x00\x00" + b"\x00" * 40))
    # ISO9660 的主卷描述符在 0x8001 处写 "CD001"——签名藏得很深，专门用来验读取窗口
    iso = bytearray(b"\x00" * 32800)
    iso[0x8001:0x8006] = b"CD001"
    (c / "ok_disc.iso").write_bytes(bytes(iso))

    return root


if __name__ == "__main__":
    out = build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT)
    print(f"已生成 {len(list(out.iterdir()))} 项（含 1 个 C 档子目录）：{out}")
