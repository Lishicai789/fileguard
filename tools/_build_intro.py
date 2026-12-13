import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fileguard import sniff  # noqa: E402 —— 必须先设好 sys.path

sniff.load_rules()
by_fam: dict[str, list] = {}
for f in sniff.formats():
    by_fam.setdefault(f.family, []).append(f)

exts: set[str] = set()
for fs in by_fam.values():
    for f in fs:
        exts.update(f.exts)
        exts.update(f.loose)

TOTAL_RULES = len(sniff.formats())
TOTAL_EXTS = len(exts)

NAMED = {"jp2": "JPEG 2000", "jxl": "JPEG XL", "postscript": "PS / EPS", "ole2": "OLE2",
         "mobi": "MOBI / AZW3", "3ds": "3DS", "aiff": "AIFF", "midi": "MIDI", "3gp": "3GP",
         "7z": "7-Zip", "iso": "ISO", "stl": "STL", "dwg": "DWG", "xps": "XPS"}
HOT = {"png", "jpeg", "gif", "webp", "heic", "pdf", "docx", "xlsx", "pptx", "ttf",
       "ai", "mp3", "mp4", "mkv", "rar", "7z", "dwg", "stl", "wps", "mpp", "pub", "caj"}

GROUPS = [
    ("image", "图片", "01", "照片、截图、素材库"),
    ("document", "文档", "02", "PDF、Office、知网、苹果"),
    ("sheet", "表格", "03", "xlsx / csv，连伪装成 xls 的都能揪"),
    ("font", "字体", "04", "ttf / otf / woff，签名最老实"),
    ("design", "设计", "05", "ai / indd / sketch / xmind"),
    ("media", "音视频", "06", "只验签名，不做解码"),
    ("archive", "压缩包", "07", "rar / 7z / iso 一眼看穿"),
    ("model", "3D 与 CAD", "08", "dwg / stl / glb"),
]
TEXT_GROUPS = [
    ("纯文本与标记", ["txt", "text", "md", "markdown", "rst", "log", "nfo", "readme"]),
    ("数据与配置", ["json", "jsonl", "ndjson", "yaml", "yml", "toml", "ini", "cfg", "conf",
                    "env", "properties", "csv", "tsv", "xml", "plist", "srt", "ass", "vtt", "lrc"]),
    ("网页与前端", ["html", "htm", "xhtml", "css", "scss", "sass", "less", "vue", "svelte",
                    "astro", "jsx", "tsx"]),
    ("编程语言与脚本", ["js", "mjs", "cjs", "ts", "py", "pyw", "ipynb", "rb", "php", "pl", "lua",
                      "go", "rs", "c", "h", "cc", "cpp", "hpp", "cs", "java", "kt", "kts", "swift",
                      "m", "mm", "scala", "sh", "bash", "zsh", "fish", "bat", "cmd", "ps1", "psm1",
                      "vbs", "sql", "r", "jl", "dart", "gradle", "cmake", "mk", "dockerfile",
                      "gitignore", "editorconfig", "lock"]),
]


def chip(key: str) -> str:
    cls = "chip hot" if key in HOT else "chip"
    return f'<span class="{cls}">{NAMED.get(key, key.upper())}</span>'


blocks = []
for idx, (fam, title, no, note) in enumerate(GROUPS, 1):
    items = by_fam.get(fam, [])
    chips = "".join(chip(f.key) for f in items)
    blocks.append(f'''      <article class="fam">
        <header class="fam-head">
          <span class="fam-no">{no}</span>
          <h3>{title}<em>{len(items)}</em></h3>
          <p>{note}</p>
        </header>
        <div class="chips tight">{chips}</div>
      </article>''')

text_chips = "".join(
    f'''        <div class="sub">
          <div class="sub-name">{name} · {len(items)}</div>
          <div class="chips tight">{"".join(f'<span class="chip">{e}</span>' for e in items)}</div>
        </div>''' for name, items in TEXT_GROUPS)
text_total = sum(len(i) for _, i in TEXT_GROUPS)
blocks.append(f'''      <article class="fam">
        <header class="fam-head">
          <span class="fam-no">09</span>
          <h3>文本<em>{text_total}</em></h3>
          <p>md / json / py / css …一个不落</p>
        </header>
{text_chips}
      </article>''')

CHIPS_HTML = "\n".join(blocks)

# 终端示意里的文件数不能硬编码：跟着清单实际跑出来的数字走
from fileguard import integrity  # noqa: E402 —— 同上

FILE_COUNT = len(integrity.collect_files(pathlib.Path(__file__).resolve().parent.parent))

# 「格式数」与「探测器数」是两个口径：有的扩展名共用一条探测器，有的格式挂两条
PROBES = len(sniff._ENTRIES)

TEMPLATE = (pathlib.Path(__file__).parent / "intro_template.html").read_text(encoding="utf-8")
out = (TEMPLATE.replace("{{CHIPS}}", CHIPS_HTML)
       .replace("{{RULES}}", str(TOTAL_RULES))
       .replace("{{EXTS}}", str(TOTAL_EXTS))
       .replace("{{FAMS}}", str(len(GROUPS) + 1))
       .replace("{{PROBES}}", str(PROBES)))
out = out.replace("{{FILES}}", str(FILE_COUNT))
# 按字节写：Windows 的文本模式会把 \n 翻成 \r\n，仓库规范化后"仓库=磁盘"就不成立了
(ROOT / "项目介绍.html").write_bytes(out.encode("utf-8"))
print(f"已生成：{TOTAL_RULES} 条规则 / {TOTAL_EXTS} 个扩展名 / {len(GROUPS) + 1} 个家族 / 清单内 {FILE_COUNT} 个文件")
