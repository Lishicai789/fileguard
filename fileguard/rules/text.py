"""纯文本 / 源代码规则。

文本类没有固定魔数，靠"能不能当文字读"来判定：
 - 扩展名本身就在文本家族里  → 高置信度
 - 扩展名是图片/其它、内容却是文本 → 低置信度（足以戳穿"文本冒充图片"）

这条规则的存在，是为了避免"只装了图片规则时，把所有 .md/.js 都判成冒名者"。
"""

from __future__ import annotations

from ..sniff import Format, Probe, looks_like_text, register

FAMILY = "text"

TEXT_EXTS = (
    # 文档
    "txt", "text", "md", "markdown", "rst", "log", "nfo", "readme",
    # 数据 / 配置
    "json", "jsonl", "ndjson", "yaml", "yml", "toml", "ini", "cfg", "conf", "env", "properties",
    "csv", "tsv", "xml", "plist", "srt", "ass", "vtt", "lrc",
    # 网页
    "html", "htm", "xhtml", "css", "scss", "sass", "less", "vue", "svelte", "astro", "jsx", "tsx",
    # 代码
    "js", "mjs", "cjs", "ts", "py", "pyw", "ipynb", "rb", "php", "pl", "lua", "go", "rs",
    "c", "h", "cc", "cpp", "hpp", "cs", "java", "kt", "kts", "swift", "m", "mm", "scala",
    "sh", "bash", "zsh", "fish", "bat", "cmd", "ps1", "psm1", "vbs", "sql", "r", "jl", "dart",
    "gradle", "cmake", "mk", "dockerfile", "gitignore", "editorconfig", "lock",
)

TEXT = Format(
    key="text",
    label="纯文本 / 源代码",
    exts=TEXT_EXTS,
    mimes=("text/plain",),
    family=FAMILY,
    canonical="txt",
)


def _text(p: Probe) -> float:
    if not looks_like_text(p.head):
        return 0.0
    # 扩展名与内容同属文本家族 → 高度可信；否则只是"内容是文字"这一条线索
    return 1.0 if p.ext in TEXT_EXTS else 0.75


register(TEXT, _text, priority=0)
