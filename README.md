# 文件体检官 · fileguard

**不信扩展名，只信字节。**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

很多事故都源于同一件事：文件的名字骗了人。一个叫 `封面.png` 的文件，里面其实是 JPEG，人眼看不出，AI 就按 PNG 去解，然后报错、或者更糟——默默解出一堆错色块。fileguard 的工作就是把这类"身份造假"当场揪出来。

```
[!!] 张冠李戴  JPEG 图像  .png  677B  封面图.png  .png 与内容不符 → 建议 .jpg
```

> 想先看个热闹？双击 **`项目介绍.html`**，一页小清新图文，把两种方案讲清楚。
> 想知道这次加了什么、哪些没验证？看 **`本次处理结果.txt`**。

## 三个平台怎么启动

`.bat` 只是 Windows 的**双击外壳**，核心一行都不依赖它——真正的工具是 `python -m fileguard`，
在 Windows / macOS / Linux 上跑的是同一份代码。

| 系统 | 双击 | 命令行 | 备注 |
|---|---|---|---|
| **Windows** | `fileguard.bat` | `python -m fileguard ...` | Win7 / 10 / 11 都行，不限于 Win11 |
| **macOS** | `fileguard.command` | `python3 -m fileguard ...` | 首次要 `chmod +x`；若被 Gatekeeper 拦，右键 → 打开 |
| **Linux** | `fileguard.sh` | `python3 -m fileguard ...` | 首次要 `chmod +x fileguard.sh` |

完整性校验同理：`verify.bat` / `verify_manifest.py` / `python -m fileguard verify`。

两点实话：

- `.sh` / `.command` 的行尾**必须是 LF**。CRLF 会让第一行的 shebang 变成 `/bin/bash^M`，
  报 `bad interpreter`，脚本根本起不来。`selfcheck` 第 3 项就是拦这个的。
- **我没在真实的 macOS / Linux 机器上跑过这两个启动器**，只在 Windows 的 Git Bash 里验过逻辑
  （`bash fileguard.sh formats` 能正常出结果）。真机上第一次跑请留意这两点。

## 快速开始

在 `文件检查` 目录下打开终端（或直接双击对应启动器）：

```bash
# 1. 体检（只读，绝不改动任何文件）
python -m fileguard scan D:/图库 --deep

# 2. 只看错配的，并导出一份给 Excel 的报告
python -m fileguard scan D:/图库 --only-mismatch --csv 体检报告.csv

# 3. 预演怎么改（仍然不动文件）
python -m fileguard fix D:/图库
```

默认递归子目录，但**跳过点开头的隐藏目录**（浏览器缓存、程序内部状态，改名会把软件弄坏）。
确实要扫就加 `--include-hidden`。

## 装成 WorkBuddy Skill（一次，之后 AI 自动发现）

仓库根自带 `SKILL.md`（可移植版：没有写死路径）。把这整个目录放进 skills 目录即可：

```bash
git clone <仓库地址> ~/.workbuddy/skills/file-format-check
# 或：下载/解压后，把文件夹复制到 ~/.workbuddy/skills/file-format-check
```

之后在会话里说「帮我看看这个文件是什么格式」，AI 会自己读到它，按流程先跑 selfcheck 再 scan。
- 若你不想放进 skills 目录：设环境变量 `FILEGUARD_HOME=<仓库根>` 也行（SKILL.md 会按它找工具）。
- Claude Code 等也吃 `SKILL.md` 的客户端：放进它自己的 skills 目录即可（其余步骤同）。
- 不支持 skill 的客户端：看下面这节，用 MCP。

## 接入 MCP（任何 MCP 客户端）

`python -m fileguard.mcp` 是**零依赖的 stdio MCP 服务器**，暴露 5 个**只读**工具：

| 工具 | 作用 |
|---|---|
| `formats` | 列出全部格式家族 / 扩展名 |
| `explain` | 查某个扩展名的真实身份、合法扩展名、首选改名 |
| `scan` | 体检一个路径（可选 `deep`、`only`、`limit`、`ext`…） |
| `fix_plan` | 只出「旧名 → 新名」计划，**不落盘** |
| `selfcheck` | 跑 11 项自检并返回退出码 |

**它不会替你改名**——真正改名回 CLI，由人选方案并过四道闸。

在客户端的 MCP 配置里加一段（字段名按你用的客户端为准）：

```json
{
  "mcpServers": {
    "fileguard": {
      "command": "python",
      "args": ["-m", "fileguard.mcp"],
      "cwd": "<仓库根>"
    }
  }
}
```

命令行可以先试：

```bash
python -m fileguard.mcp --list-tools
python -m fileguard.mcp --call explain --args '{"name": "png"}'
python -m fileguard.mcp --call scan --args '{"path": "D:/图库", "only": "mismatch"}'
```

## 两种落盘方案，由你来选

预演永远不改任何东西。确认无误后，二选一：

### 方案一 · 另存副本（推荐）

```bash
python -m fileguard fix D:/图库 --mode copy
python -m fileguard fix D:/图库 --mode copy --out D:/图库_已修正
```

原件一个字节都不动；不给 `--out` 时自动建 `<原目录>_已修正`。

### 方案二 · 原地改名

```bash
python -m fileguard fix D:/图库 --mode inplace --yes
```

只改名、从不删除；非交互环境必须显式 `--yes`；自动生成 `fileguard_改名流水_时间.jsonl`。

在终端里不加 `--mode` 跑 `fix`，会弹出 1/2/3 选择菜单，**不替你做主**。

## 判定档位

| 标记 | 含义 | 建议动作 |
|---|---|---|
| `[OK]` | 扩展名与内容一致（含 `兼容扩展名` 情形） | 无 |
| `[--]` | 空文件 | 多半是下载失败 |
| `[??]` | 缺扩展名 / 认不出 | 人工看一眼（**不会**据此改名） |
| `[!!]` | 张冠李戴 | `fix` 可自动纠正 |
| `[XX]` | 内容损坏 | 换来源重新获取 |

退出码：`0` 干净、`1` 跑完但有异常、`2` 中途失败、`3` 依赖不通或被闸拦（**根本没开始**）。

## 覆盖范围 · 115 个格式 / 116 条探测器 / 291 个扩展名

**图片 · 26**
PNG / JPEG / GIF / BMP / TIFF / WebP / HEIC·HEIF / AVIF / ICO / CUR / SVG / PSD / JPEG 2000 /
JPEG XL / DDS / KTX·KTX2 / OpenEXR / GIMP XCF / QOI / Netpbm / TGA / RAW 家族 CR2·RAF·RW2·ORF·X3F

**文档 · 35**
PDF / DOCX / DOC / PPTX / PPT / RTF / ODT / ODP / EPUB / ZIP / OLE2 兜底 /
WPS（.wps .wpt .et .ett .dps .dpt，与 Office 二进制同构）/ Microsoft Works /
Access（.mdb .accdb）/ Visio（.vsd .vsdx）/ OneNote（.one）/ XPS（.xps .oxps）/ **Project（.mpp .mpt）** / **Publisher（.pub）** /
Outlook 数据（.pst .ost）/ 邮件（.eml .emlx .oft）/ Kindle（.mobi .azw3）/ .fb2 / .cbz /
DjVu / CHM / 苹果 iWork（.pages .numbers .key）/ 知网 CAJ（.caj .kdh .nh）/ 日历名片（.ics .vcf）

**表格 · 5**
XLSX / XLSB / XLS / ODS / CSV·TSV

**字体 · 6**
TTF / OTF / TTC / WOFF / WOFF2 / EOT

**设计 · 4**
AI / PostScript（PS·EPS）/ InDesign（.indd）/ Sketch（.sketch）/ 另含 XMind、Evernote 导出

**音视频 · 19**
MP3 / FLAC / WAV / OGG·OPUS / M4A / AAC / WMA / AMR / MIDI / AIFF ／
MP4 / MOV / MKV / WebM / AVI / WMV / FLV / MPG·VOB / 3GP

**压缩包与镜像 · 9**
RAR / 7Z / TAR / GZ / BZ2 / XZ / ZST / CAB / ISO

**3D 与 CAD · 10**
DWG / DXF / STL / OBJ / GLB / GLTF / FBX / 3DS / PLY / STEP

**文本 · 85（全部列出）**

- **纯文本与标记（8）**　txt、text、md、markdown、rst、log、nfo、readme
- **数据与配置（19）**　json、jsonl、ndjson、yaml、yml、toml、ini、cfg、conf、env、properties、csv、tsv、xml、plist、srt、ass、vtt、lrc
- **网页与前端（12）**　html、htm、xhtml、css、scss、sass、less、vue、svelte、astro、jsx、tsx
- **编程语言与脚本（46）**　js、mjs、cjs、ts、py、pyw、ipynb、rb、php、pl、lua、go、rs、c、h、cc、cpp、hpp、cs、java、kt、kts、swift、m、mm、scala、sh、bash、zsh、fish、bat、cmd、ps1、psm1、vbs、sql、r、jl、dart、gradle、cmake、mk、dockerfile、gitignore、editorconfig、lock

## 几个"看起来简单其实很刁"的判定

- **docx 与 zip 签名一模一样**，只能看壳里有没有 `word/document.xml`；xlsx 看 `xl/workbook.xml`。
- **doc / xls / ppt / msg 共用一张 OLE2 脸**，得进目录表找 `WordDocument`、`Workbook` 这些内部流。
- **`.wps / .et / .dps` 与 Office 二进制同构**：走「兼容扩展名」通道，认它但不催人改名。
- **`.ai` 内核就是 PDF**：AI 规则优先级高于 PDF，否则每张插图都会被劝着改成 `.pdf`。
- **`.caj` 不是一种格式**：`CAJ\0`、`KDH`、`HN`、`TEB`、`0xC8` 共用一个后缀。强签名直接认，
  弱签名（1~2 字节）必须扩展名也指向知网格式——否则 Chromium 的 `.log` 会集体冤判。
- **截断的 docx 判「损坏」**，不会建议改名成 `.zip` 把问题藏起来。
- **ISO9660 的签名在 0x8001（32769 字节）处**，所以读取窗口开到 32KB——只看前 4KB 的话，ISO 永远认不出来。
- **STL 的二进制版没有魔数**，靠"文件大小 = 84 + 面数×50"反推；改过尾巴或面数写错就失效。
- **认不出时只报告"它可能是什么"，绝不据此改名。**

## 安全边界

- **默认只读**：`scan` 不改文件；`fix` 不加 `--mode` 只是预演。
- **只改名，从不删除**；重名自动加 `_2`。
- 原地改名有二次确认，并自动留 JSONL 流水。
- **默认不碰隐藏目录**，避免改坏浏览器等软件的内部文件。

### 四道闸（不响，但会拦）

| 闸 | 触发条件 | 行为 |
|---|---|---|
| 进门闸 | `--deep` 但没装 Pillow | 直接退出码 `3`，说明"深度校验一处都没跑"，而不是逐文件假装跳过 |
| 目录闸 | 输出目录是盘根 / 用户主目录 / 桌面·下载 / 与源目录相同 | 拒绝，并说明原因（桌面上混进一堆成品，是真实发生过的事故） |
| 磁盘闸 | 复制模式预计写入 > 可用空间 90% | 拒绝开工（"写到一半盘满"是最常见的最后一步失败） |
| 人闸 | 同一环节连续失败 2 次 | 立即停手，报最后一条错误原文 + 两条备选，退出码 `2` |

闸门自测：`python tests/check_gates.py`（会主动激一下，确保它们真的会响）

## 发布与完整性校验（给收件人一把尺子）

这个工具会改你的文件名，所以你有权确认「拿到手的是不是作者发的这一份」——不必信任任何人，算一遍哈希即可。

三个入口，共用同一份判定逻辑（`fileguard/integrity.py`）：

| 谁用 | 怎么用 |
|---|---|
| **agent 自己** | `python -m fileguard verify`（开跑前自查，不用问用户） |
| 收件人命令行 | `python verify_manifest.py <目录>` |
| 收件人双击 | **`verify.bat`**（窗口会停住，不会一闪就没） |
| 作者发版前 | `python make_manifest.py`（重新生成清单） |

> 别让用户去双击 `.py`——Windows 上很可能被编辑器接管，或者黑窗一闪就关，
> 用户以为"没反应"。要双击就用 `.bat`，并且 `pause` 住。

- 三项全一致 → 退出码 `0`；有差异 → `1`；找不到清单 → `2`（**没有依据，就别运行**）。
- 「多没多」这一项别忽略：只在目录里多放一个 `sitecustomize.py` 或 `.pth`，就能不改你任何一行代码而生效。
- 改了任何文件后要**重新生成清单**，否则校验会（正确地）报「被改过」。

> 清单与文件请**分两条渠道**发给对方：同一条消息一起发，一起被换掉也能自洽。

## 自检：一条命令

```bash
python -m fileguard selfcheck            # 完整性 + 闸门 + 启动器 + 语法 + 换行符 + 样本 + MCP + 文档对账
python -m fileguard selfcheck --refresh   # 刚改过源码时：先重建清单再自检
python -m fileguard selfcheck --json      # 机器可读，给 agent 解析
```

输出长这样（退出码 `0` 全过 / `1` 有问题 / `2` 环境不全）：

```
1. ✓ 完整性              55 个文件一致
2. ✓ 闸门               结论：全部闸门正常
3. ✓ 启动器              2 个 .bat 纯 ASCII；2 个 sh/command 均 LF+shebang
4. ✓ 语法               39 个 .py 均可编译
5. ✓ 换行符              全部文本文件为 LF
6. ✓ 样本 _samples      11 个：正常3  空1  缺扩展名1  错配6（缺 Pillow：按签名档比对）
7. ✓ 样本 _samples_docs 15 个：正常9  错配5  损坏1
8. ✓ 样本 _samples_more 48 个：正常44  错配4
9. ✓ 样本 real          3 个：正常3
10. ✓ MCP              stdio 握手 + 5 个只读工具 + explain(png) 可用
11. ✓ 文档对账            3 份文档 · 115 格式 / 55 文件 / 11 项自检
结论：全部通过（11/11）
```

第 3 项是给启动器上的保险：`.bat` 若混进非 ASCII 字符，cmd 在 65001 代码页下会把半句话当命令执行，
窗口闪一下就关，用户以为"双击没反应"。

> 全部检查只用标准库，**不需要装任何东西**。本工具只回答"这个文件是什么格式"，
> 不对任何人的代码质量提要求。

基准数字在 `tests/expected.json`。改规则后数字变了又解释不清，就是改坏了——
我实测过：把 CAJ 判据改坏，第 1 项（完整性）和第 5 项（样本 `正常 43≠44`）会同时报红。

`--refresh` 刻意不自动：清单不符可能是你改的，也可能是别人动过手脚，自动重建会把后者一起洗白。

### 想分开跑也行

```bash
python tests/make_samples.py         # 11 个图片样本
python tests/make_doc_samples.py     # 15 个文档/表格样本（含手工拼的 OLE2）
python tests/make_more_samples.py    # 48 个 A/B/C 档样本
python -m fileguard scan tests/real  # 3 个文件（2 个第三方样本 + 许可说明），必须全判正常
python tests/check_gates.py         # 四道闸门（依赖/目录/磁盘/人闸）必须全部会响
python -m fileguard verify          # 只查完整性（改没改/少没少/多没多）
python -m fileguard scan tests/_samples --deep       # 期望 错配6 / 损坏1
python -m fileguard scan tests/_samples_docs --deep  # 期望 错配5 / 损坏1
python -m fileguard scan tests/_samples_more        # 期望 48 个：正常44 / 错配4
```

加了新规则后跑一遍，不漏判、不误伤才算过关。

## 目录

```
文件检查/
├─ 项目介绍.html           海报式介绍页（双击即开，离线；由 tools/ 生成）
├─ tools/                  介绍页构建 / 打包 / 文档对账（三个开发脚本）
├─ fileguard.sh            Linux 启动器（LF 行尾）
├─ fileguard.command       macOS 启动器（LF 行尾）
├─ MANIFEST.sha256         完整性清单（逐文件 sha256）
├─ make_manifest.py        生成清单
├─ verify_manifest.py      校验清单（命令行）
├─ verify.bat              校验清单（双击，带 pause）
├─ SKILL.md               可移植版 WorkBuddy Skill（装进 skills 目录即被 AI 自动发现）
├─ 本次处理结果.txt        上一轮改动的结果说明（成功/失败/不知道）
├─ fileguard.bat           Windows 启动器
├─ fileguard/              Python 包本体（包名保持 ASCII）
│  ├─ cli.py               命令行（scan / fix / formats / selfcheck / verify / explain）
│  ├─ core.py              判定与处置
│  ├─ sniff.py             签名引擎 + 规则注册表（rules/ 全自动加载）
│  ├─ ole.py               OLE2 目录解析（分 doc/xls/ppt/vsd/works）
│  ├─ ziprobe.py           ZIP 内部清单（分 docx/xlsx/pptx/ods/epub/iwork…）
│  ├─ report.py            表格 / JSON / CSV 输出
│  ├─ integrity.py         完整性清单（生成 / 校验，唯一一份跳过规则）
│  ├─ selfcheck.py         一条命令跑完所有自检
│  ├─ mcp.py               MCP 服务器（stdio，零依赖；5 个只读工具）
│  └─ rules/
│     ├─ images.py         图片 26
│     ├─ documents.py      文档 13（PDF/Office/RTF/EPUB/ZIP…）
│     ├─ office_extra.py   办公周边 7（Works/Access/Visio/OneNote/XPS）
│     ├─ mail.py           邮件 2
│     ├─ ebook.py          电子书 5
│     ├─ apple_iwork.py    iWork 1
│     ├─ cnki.py           知网 CAJ 1
│     ├─ calendar.py       日历名片 2
│     ├─ media.py          音视频 19
│     ├─ archives.py       压缩包与镜像 9
│     ├─ models.py         3D 与 CAD 10
│     ├─ sheets.py         表格 5
│     ├─ fonts.py          字体 6
│     ├─ design.py         设计 6
│     ├─ text.py           文本 85
│     └─ _template_example.py
├─ tests/                  样本生成器 + real/ 真实样本（Apache Tika 测试语料）
└─ README.md
```

> 外层文件夹叫「文件检查」，内层 Python 包仍叫 `fileguard`（包名需 ASCII），
> 命令始终是 `python -m fileguard ...`，在 `文件检查` 目录下执行。

零第三方依赖即可跑（`--deep` 才需要 Pillow）。

## 发到 GitHub 之前

这个目录已经按"可以直接推"整理过，仍有四件事需要你拍板：

1. **许可证：MIT，已落地。** 仓库里有 `LICENSE`（标准 MIT 全文），README 顶部有徽章。
   署名已填：`Copyright (c) 2026 Lishicai789`（要改成别名的脚注告诉我）。
2. **第三方样本不入库。** `tests/real/` 里两个文件来自 Apache Tika（Apache-2.0），
   已在 `.gitignore` 中排除，另附 `来源与许可.txt` 说明出处；不下载时自检会把这一套记为"跳过"。
3. **`MANIFEST.sha256` 要不要入库？** 建议**要**——别人 clone 下来第一件事就能验完整性。
   代价是：谁改了任何文件，都得跑一次 `python -m fileguard selfcheck --refresh`，
   否则自检第 1 项会（正确地）报"被改过"。这条建议直接写进 CONTRIBUTING 或 README。
4. **`__pycache__` 与测试产物不要提交**：`.gitignore` 已覆盖 `tests/_samples*/`、`*.pyc`、改名流水。

推之前的自检：

```bash
python -m fileguard selfcheck          # 11 项全过再推
```

## 许可与署名

本项目采用 **MIT License**（`LICENSE` 含全文）。

可以做的：**商用、修改、合并、再发布、私有化**，都不用问、不用付钱、不用公开你的改动。
唯一的义务：**保留版权声明和那段许可文本**——复制 `LICENSE` 或在自己文件里附一份即可。

```
Copyright (c) 2026 Lishicai789
MIT License · https://opensource.org/licenses/MIT
```

MIT 只给"能用"，不给"担保"：软件按原样提供，不附带任何明示或暗示的保证，
出了问题（比如它把你文件改了名、或者没识别出某个伪装文件）作者不承担责任。
这对一个**会动用户文件名**的工具尤其值得说清楚——它已内置预演、副本模式、人闸和完整性校验，
但剩下的风险由使用者判断。

## 局限（必须说清楚）

- **音视频 / 压缩包 / 3D 模型只做签名校验，明确不做解码验证**。报告「说明」列会逐条标注；
  加 `--deep` 时汇总后还会额外打一行提示。这是取舍：解码要引入 FFmpeg 等重依赖，
  换来的只是「能不能播放」，而本工具只回答「它是什么格式」。
- 签名校验只看文件头尾，**不等于完整解码**。
- `.mpp` 靠 `TBknd*` 流族、`.pub` 靠 `Quill`+`Escher` 流族判定，两者都用真实文件验证过
  （见 `tests/real/`）。`Publisher` 里也有 `CONTENTS` 流，所以 Works 判据专门做了排除。
- iWork 只判家族（Pages/Numbers/Keynote 之一），不细分是哪一款。
- 二进制 STL 靠「大小 = 84 + 面数×50」反推；EOT 靠版本字段 + 扩展名，置信度 0.6~0.9。
- 极端格式（.afdesign、.cdr、TEB 加密 CAJ）没有可靠签名，宁可不收录也不瞎猜。
