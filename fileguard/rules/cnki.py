"""知网文献（A 档）：.caj / .kdh / .nh。

这是最有意思的一组：**后缀只有一个，里面却住着五种东西**。
  CAJ\\0  → 自带目录 + 去掉头部的 PDF 正文
  KDH    → XOR 加密的 PDF（密钥 FZHMEI）
  HN/C8  → 按页存图（JBIG/JPEG）+ 压缩文本
  %PDF   → 干脆就是改了后缀的普通 PDF
  TEB    → 加密变体，无公开解法

所以本规则的判定是"宽进"，但**不抢 PDF 的活**：
真正的 PDF 会被 PDF 规则以 1.0 拿下，从而提示"这其实是 .pdf"——这就值回票价了。
"""

from __future__ import annotations

from fileguard.sniff import Format, Probe, register

FAMILY = "document"

CAJ = Format(
    key="caj",
    label="知网 CAJ/KDH 文献",
    exts=("caj", "kdh", "nh"),
    family=FAMILY,
    canonical="caj",
)


def _caj(p: Probe) -> float:
    if p.size < 256:
        return 0.0
    # 强签名：四字节级，跨格式误判风险低
    if p.startswith(b"CAJ"):          # CAJ\0
        return 1.0
    if p.startswith(b"KDH "):         # KDH（含尾随空格）
        return 1.0
    # 弱签名：一两个字节，信息量太少，必须扩展名也指向知网格式才敢认。
    # （Chromium 的 LevelDB .log 起手就是 0xC8，不设这道门槛会集体冤判）
    if p.ext not in CAJ.exts:
        return 0.0
    if p.startswith(b"TEB"):
        return 0.85
    if p.startswith(b"HN") and p.size > 2048:
        return 0.8
    if p.head[:1] == b"\xc8":         # C8 变体
        return 0.7
    return 0.0


register(CAJ, _caj, priority=11)
