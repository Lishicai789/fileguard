"""生成文档 / 表格样本：真文件 + 冒名者。

OLE2 容器按二进制规范手工拼最小结构（含指定内部流名），
不依赖任何 Office 软件，也不需要 olefile。
"""

from __future__ import annotations

import shutil
import struct
import sys
import zipfile
from pathlib import Path

FREESECT = 0xFFFFFFFF
ENDOFCHAIN = 0xFFFFFFFE
FATSECT = 0xFFFFFFFD
ROOT = Path(__file__).parent / "_samples_docs"


def ole_with_stream(name: str) -> bytes:
    """造一个只有一条目录记录的最小 OLE2 文件。"""
    hdr = bytearray(512)
    hdr[0:8] = bytes.fromhex("d0cf11e0a1b11ae1")
    hdr[24:26] = struct.pack("<H", 0x003E)
    hdr[26:28] = struct.pack("<H", 0x0003)
    hdr[28:30] = struct.pack("<H", 0xFFFE)
    hdr[30:32] = struct.pack("<H", 9)          # 512 字节扇区
    hdr[32:34] = struct.pack("<H", 6)
    hdr[44:48] = struct.pack("<I", 1)          # FAT 扇区数
    hdr[48:52] = struct.pack("<I", 1)          # 目录起始扇区
    hdr[56:60] = struct.pack("<I", 4096)
    hdr[60:64] = struct.pack("<I", ENDOFCHAIN)
    hdr[64:68] = struct.pack("<I", 0)
    hdr[68:72] = struct.pack("<I", ENDOFCHAIN)
    hdr[72:76] = struct.pack("<I", 0)
    difat = [0] + [FREESECT] * 108
    hdr[76:512] = b"".join(struct.pack("<I", x) for x in difat)

    fat = [FATSECT, ENDOFCHAIN] + [FREESECT] * 126
    fat_sector = b"".join(struct.pack("<I", x) for x in fat)

    entry = bytearray(128)
    raw = name.encode("utf-16-le") + b"\x00\x00"
    entry[0:len(raw)] = raw
    entry[64:66] = struct.pack("<H", len(raw))
    entry[66] = 2                              # 2 = stream
    dir_sector = bytes(entry) + b"\x00" * 384

    return bytes(hdr) + fat_sector + dir_sector


def _zip(path: Path, members: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)


def build(root: Path = ROOT) -> Path:
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)

    docx = dict([
        ("[Content_Types].xml", b"<Types/>"),
        ("word/document.xml", b"<w:document/>"),
    ])
    xlsx = dict([
        ("[Content_Types].xml", b"<Types/>"),
        ("xl/workbook.xml", b"<workbook/>"),
    ])
    pptx = dict([
        ("[Content_Types].xml", b"<Types/>"),
        ("ppt/presentation.xml", b"<presentation/>"),
    ])

    # 真文件
    _zip(root / "ok_report.docx", docx)
    _zip(root / "ok_sheet.xlsx", xlsx)
    _zip(root / "ok_slides.pptx", pptx)
    (root / "ok_old.doc").write_bytes(ole_with_stream("WordDocument"))
    (root / "ok_old.xls").write_bytes(ole_with_stream("Workbook"))
    (root / "ok_old.ppt").write_bytes(ole_with_stream("PowerPoint Document"))
    (root / "ok_doc.pdf").write_bytes(
        b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
    (root / "ok_data.csv").write_text(
        "姓名,城市,金额\n张三,北京,1200\n李四,上海,980\n王五,广州,1500\n", encoding="utf-8")
    (root / "ok_note.rtf").write_bytes(b"{\\rtf1\\ansi hello}")

    # 冒名者
    _zip(root / "lie_docx_as_doc.doc", docx)            # 新瓶装旧标签
    _zip(root / "lie_xlsx_as_xls.xls", xlsx)
    (root / "lie_pdf_as_docx.docx").write_bytes(
        b"%PDF-1.7\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n")
    (root / "lie_xlsx_as_csv.csv").write_bytes((root / "ok_sheet.xlsx").read_bytes())

    # 其实是 CSV，却挂了个 xls 名头
    (root / "lie_csv_as_xls.xls").write_text(
        "a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")

    # 截断的 docx（ZIP 头对、内容残）
    data = (root / "ok_report.docx").read_bytes()
    (root / "truncated.docx").write_bytes(data[: len(data) // 2])

    return root


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    out = build(target)
    print(f"已生成 {len(list(out.iterdir()))} 个样本：{out}")
