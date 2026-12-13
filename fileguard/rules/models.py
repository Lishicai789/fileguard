"""【可选扩展包 · 大生态】3D 模型 / CAD 规则。

这一族最容易翻车：
- STL 的二进制版**没有魔数**，只能靠「大小 = 84 + 面数 × 50」反推；
- OBJ / GLTF / DXF 都是文本，只能看结构关键词；
- IGES 干脆没有可靠签名 —— 我们不猜，宁可报"认不出"。

所以这里的置信度普遍偏低（0.8~0.9），并且 DXF 靠优先级压过 text 规则。
"""

from __future__ import annotations

from ..sniff import Format, Probe, register

FAMILY = "model"


def _f(key, label, exts, mimes=(), canonical=None) -> Format:
    return Format(key=key, label=label, exts=exts, mimes=mimes,
                  family=FAMILY, canonical=canonical)


DWG = _f("dwg", "AutoCAD 图纸（dwg）", ("dwg",), ("image/vnd.dwg",))
DXF = _f("dxf", "AutoCAD 交换图（dxf）", ("dxf",), ("image/vnd.dxf",))
STL = _f("stl", "3D 打印模型（stl）", ("stl",), ("model/stl",))
OBJ = _f("obj", "Wavefront 3D 模型（obj）", ("obj",), ("model/obj",))
GLB = _f("glb", "glTF 二进制模型（glb）", ("glb",), ("model/gltf-binary",))
GLTF = _f("gltf", "glTF 模型（gltf）", ("gltf",), ("model/gltf+json",))
FBX = _f("fbx", "FBX 模型", ("fbx",), ("application/octet-stream",))
TDS = _f("3ds", "3ds Max 模型（3ds）", ("3ds",), ("application/x-3ds",))
PLY = _f("ply", "PLY 点云/网格", ("ply",), ("application/octet-stream",))
STEP = _f("step", "STEP 工业模型（step/stp）", ("step", "stp"), ("model/step",), canonical="step")


def _dwg(p: Probe) -> float:
    if not p.head.startswith(b"AC10"):
        return 0.0
    return 1.0 if p.head[2:6].isdigit() else 0.85


def _dxf(p: Probe) -> float:
    text = p.text_head(4096)
    if not text:
        return 0.0
    head = text.lstrip("\ufeff \t\r\n")
    if not head.startswith("0"):
        return 0.0
    hits = sum(1 for k in ("SECTION", "HEADER", "ENTITIES", "ACADVER") if k in text)
    return 0.9 if hits >= 2 else 0.0


def _stl(p: Probe) -> float:
    head = p.head.lstrip()
    if head[:5].lower() == b"solid" and b"facet" in p.head[:2048].lower():
        return 0.9                                  # ASCII STL
    if p.size >= 84:
        faces = int.from_bytes(p.head[80:84], "little")
        if faces and p.size == 84 + faces * 50:
            return 0.95                             # 二进制 STL：靠尺寸反推
    return 0.0


def _obj(p: Probe) -> float:
    text = p.text_head(4096)
    if not text:
        return 0.0
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 3:
        return 0.0
    verts = sum(1 for ln in lines if ln.startswith("v "))
    faces = sum(1 for ln in lines if ln.startswith(("f ", "vn ", "vt ")))
    return 0.88 if verts >= 2 and faces >= 1 else 0.0


def _glb(p: Probe) -> float:
    return 1.0 if p.head.startswith(b"glTF") else 0.0


def _gltf(p: Probe) -> float:
    text = p.text_head(4096)
    if not text or '"asset"' not in text:
        return 0.0
    return 0.85 if ('"scenes"' in text or '"meshes"' in text or '"nodes"' in text) else 0.0


def _fbx(p: Probe) -> float:
    if p.head.startswith(b"Kaydara FBX Binary"):
        return 1.0
    return 0.8 if p.head.lstrip()[:4] == b"; FBX" else 0.0


def _3ds(p: Probe) -> float:
    # 注意：只认 4D 4D 00 05。放宽到「MM 开头」会撞上 TIFF 大端（MM\x00*），
    # 而 3ds 的 priority 更高，会把所有大端 TIFF 吞掉。
    return 1.0 if p.head[0:4] == b"\x4d\x4d\x00\x05" else 0.0


def _ply(p: Probe) -> float:
    return 1.0 if p.head.lstrip().startswith(b"ply") else 0.0


def _step(p: Probe) -> float:
    text = p.text_head(2048)
    return 0.95 if "ISO-10303-21" in text else 0.0


register(DWG, _dwg, priority=11)
register(DXF, _dxf, priority=6)      # 必须压过 text（dxf 也在文本家族里）
register(STL, _stl, priority=8)
register(OBJ, _obj, priority=6)
register(GLB, _glb, priority=11)
register(GLTF, _gltf, priority=6)
register(FBX, _fbx, priority=11)
register(TDS, _3ds, priority=11)
register(PLY, _ply, priority=8)
register(STEP, _step, priority=9)
