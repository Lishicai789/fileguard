---
name: file-format-check
description: 用 fileguard 核验文件「真实格式」与扩展名是否相符，覆盖 115 个格式 / 291 个扩展名（图片、文档、表格、字体、设计、音视频、压缩包、3D、文本，全部默认启用）；专治 jpg 改名成 png、docx 存成 doc、知网 caj 其实是 pdf 这类冒名顶替（下游 AI 按扩展名解析就会出错），并可按「另存副本」或「原地改名」两种方案批量修正；也用于找出损坏/截断的图片与 Office 文件。当用户说「检查文件格式」「扩展名和内容不符」「这批图片/文档格式对不对」「AI 识别图片报错」「批量改扩展名」「文件体检」时使用。
agent_created: true
---

# 文件体检官（fileguard）

**原则：不信扩展名，只信字节。** 文件名会撒谎，文件头的 magic bytes 不会。

## 工具位置（先定位，再动手）

本 skill 可能与工具本体放在一起，也可能单独安装。按顺序找「仓库根」：

1. **当前目录**下有 `fileguard/` 和 `SKILL.md` → 就是它
2. 环境变量 `FILEGUARD_HOME`（Windows `%FILEGUARD_HOME%`；macOS / Linux `$FILEGUARD_HOME`）
3. 本 `SKILL.md` 所在目录下有 `fileguard/`（整仓库 clone 进 `~/.workbuddy/skills/file-format-check/` 时成立）
4. 都找不到 → 问用户仓库 clone 到哪了

下文 `<仓库根>` 指上面找到的目录；**命令都在仓库根执行**：

```bash
cd "<仓库根>" && python -m fileguard <子命令>
```

找不到就停下来问，不要自己另写脚本——它是**跨平台、零第三方依赖**的 Python 包
（`--deep` 才需要 Pillow）。也不要临时写 Pillow / python-magic 脚本重复造轮子。

## 标准流程

### 第零步：一条命令自检（agent 自己跑，不要推给用户）

```bash
cd "<仓库根>" && python -m fileguard selfcheck
```

**11 项，一个退出码**（四套样本算 4 项）：

| # | 查什么 | 失败意味着 |
|---|---|---|
| 1 | 完整性（清单内全部文件的 sha256） | 源码被改过 / 缺失 / 多出 —— 可能你刚改的，也可能有外部改动 |
| 2 | 四道闸门（依赖 / 目录 / 磁盘 / 人闸） | 安全阀失灵，改名操作不再受保护 |
| 3 | 启动器（`.bat` 纯 ASCII / `.sh`·`.command` LF + shebang） | 启动器混进中文会让 cmd 读错行；CRLF 报 `bad interpreter` |
| 4 | 语法（标准库 `compile()` 全部 `.py`） | 源码有语法错，工具根本起不来 |
| 5 | 换行符（全部文本文件 LF） | 清单逐字节校验会假红（内容没错也算"被改过"） |
| 6–9 | 四套小样本回归 | 规则改坏了（差异写成 `正常 43≠44` 这种） |
| 10 | MCP 协议冒烟（stdio 握手 + 5 个工具 + `explain(png)`） | MCP 客户端眼里工具是"死的" |
| 11 | 文档对账 | README / 介绍页 / 报告的数字与代码事实不一致 |

**全部检查只用标准库，不要求用户安装任何东西。**（没装 Pillow 时第 6 项自动按"签名档"比对并标注
`缺 Pillow：按签名档比对`——不静默跳过、也不算失败。）这个工具只回答「文件是什么格式」，
**不对任何人的代码质量提要求**——别把代码检查、格式化建议塞进它的运行流程。

退出码 `0` 全过才动手；`1` 有问题，**先把 ✗ 那几行原样报给用户**，别自己抹平；
`2` 环境不全（缺样本或没有清单）——如实说"无法确认"，不要假装验过。

**`--refresh` 的使用分寸（重要）**：只有你**确定刚改过源码**时才加
`python -m fileguard selfcheck --refresh`（它先按当前文件重建清单再自检）。
清单不一致有两种可能——你改的，或别人动过手脚；无条件自动重建会把后者也"洗白"。

**这件事由你做，不要让用户去双击 `.py`。** 用户若想自己验，按系统给双击入口：
Windows `verify.bat`；macOS `fileguard.command`（首次 `chmod +x`）；Linux `fileguard.sh`。
或只查完整性：`python -m fileguard verify`。
`.bat` 只是 Windows 双击外壳，工具本体跨平台（`python -m fileguard`）；别让 macOS / Linux 用户去点 `.bat`。

### 若你是通过 MCP 接入的

工具列表里若出现 `scan` / `explain` / `formats` / `fix_plan` / `selfcheck`（由 `python -m fileguard.mcp` 提供），
**优先直接调这些工具**（全部只读）：

| 工具 | 用途 |
|---|---|
| `formats` | 列出支持的家族 / 格式 / 扩展名 |
| `explain` | 查某个扩展名的真实身份、合法扩展名、首选改名 |
| `scan` | 体检一个路径（`deep` 需 Pillow，缺了会报错而不是静默跳过） |
| `fix_plan` | 只出"旧名→新名"的改名计划，**不落盘** |
| `selfcheck` | 跑 11 项自检，返回报告与退出码 |

**真正改名必须回到 CLI**，由用户选方案并过四道闸（`--yes` 只能经人明确同意）。

### 第一步：体检（只读，必须最先做）

```bash
cd "<仓库根>" && python -m fileguard scan <路径...> --deep
```

- 多个路径可并列；目录默认递归，但**跳过点开头的隐藏目录**（浏览器缓存等）；确实要扫加 `--include-hidden`。
- `--deep`：真的解码一次（图片走 Pillow、Office 走 ZIP/OLE 结构、PDF 看尾部标记）。
- 要报告加 `--csv 报告.csv`（Excel 直接打开）或 `--json 报告.json`；只看错配加 `--only-mismatch`。
- 没有 Pillow 时 `--deep` 会 **exit 3** 并明说"一处都没跑"（不是失败，是没开始）——不要改成静默跳过。

判定档位：`[OK]` 正常 / `[--]` 空文件 / `[??]` 缺扩展名或认不出 / `[!!]` 张冠李戴 / `[XX]` 内容损坏。
退出码：`0` 干净、`1` 有异常、`2` 中途失败、`3` 依赖不通或被闸拦（没开始）。

### 第二步：汇报

把关键行直接贴给用户（尤其 `[!!]` 与 `[XX]`），并概括"共检查 N 个，M 个扩展名与内容不符"。
**不要只说"检查完成"，要说出具体文件名和真实格式。**

### 第三步：让用户二选一，再落盘

```bash
python -m fileguard fix <路径...>          # 默认预演，不改任何文件
```

| 方案 | 命令 | 特点 |
|---|---|---|
| 方案一 · 另存副本（优先推荐） | `--mode copy --out <新目录>` | 原件一个字节都不动 |
| 方案二 · 原地改名 | `--mode inplace --yes` | 改原文件名，自动留 JSONL 流水 |

规则：默认走方案一；方案二必须先得到用户明确同意再加 `--yes`，不要顺手加。
交出 `fix` 前形态：默认预演（只列出会怎么改，不动盘）。

### 内置四道闸（被拦时退出码 3 或 2，不要绕过）

- `--deep` 但环境没有 Pillow → 退出码 3，明确告知"深度校验没开始"，不要逐文件静默跳过。
- 完整性清单不一致 → 先报告差异，**用户确认前不要执行 fix**（改名是不可逆动作）。
- 输出目录是盘根 / 用户主目录 / 桌面 / 下载 / 与源目录相同 → 拒绝。
- 复制模式预计写入超过可用空间 90% → 拒绝，建议换盘或分批。
- 同一环节连续失败 2 次 → 停手，报错误原文 + 两条备选。

被闸拦时**不要尝试绕过**（换写法重试同一条命令也算），先把拦截原因转述给用户。

## 覆盖范围

**115 个格式 · 116 条探测器 · 291 个扩展名（全部默认启用）**

- 图片 26：PNG / JPEG / GIF / BMP / TIFF / WebP / HEIC / AVIF / ICO / SVG / PSD / JXL / RAW…
- 文档 35：PDF / DOCX / DOC / PPTX / PPT / RTF / ODT / ODP / EPUB / ZIP / OLE2 /
  WPS（wps·wpt·et·ett·dps·dpt）/ Works / Access（mdb·accdb）/ Visio / Project（mpp）/ Publisher（pub）/
  OneNote / XPS / PST·OST / EML / MOBI·AZW3 / FB2 / CBZ / DjVu / CHM / iWork / 知网 CAJ / ICS / VCF
- 表格 5：XLSX / XLSB / XLS / ODS / CSV·TSV
- 字体 6：TTF / OTF / TTC / WOFF / WOFF2 / EOT
- 设计 4：AI / PS·EPS / INDD / SKETCH，另含 XMind、Evernote
- 音视频 19：mp3 / flac / wav / ogg / m4a / aac / wma / amr / midi / aiff / mp4 / mov / mkv / webm / avi / wmv / flv / mpg / 3gp
- 压缩包与镜像 9：rar / 7z / tar / gz / bz2 / xz / zst / cab / iso
- 3D 与 CAD 10：dwg / dxf / stl / obj / glb / gltf / fbx / 3ds / ply / step
- 文本 85（全部列出见 README）：txt md json yaml toml csv xml html css js ts py …

### 判定的关键知识（回答用户时可直接引用）

- docx 与 zip 签名相同，靠内部 `word/document.xml` 区分；xlsx 看 `xl/workbook.xml`。
- doc/xls/ppt/msg 共用 OLE2 头，靠内部流名区分；`.wps/.et/.dps` 走「兼容扩展名」——**认它，但不催改名**。
- `.ai` 内核就是 PDF，AI 规则优先级压过 PDF，不会被劝着改成 `.pdf`。
- `.caj` 是 5 种东西共用后缀；弱签名必须配合扩展名才认。
- 截断的 docx 判「损坏」，**不会**建议改名成 `.zip`。认不出时只报告"可能是什么"，绝不据此改名。
- `.mpp` 靠 `TBknd*` 流族、`.pub` 靠 `Quill`+`Escher` 流族，都用真实文件验证过；iWork 只能判到家族，如实说。

## 扩展新格式

主程序自动加载 `fileguard/rules/*.py`，规则函数返回 0~1 置信度，最高分胜出，打平看 priority：

```python
from fileguard.sniff import Format, Probe, register

MP3 = Format(key="mp3", label="MP3 音频", exts=("mp3",), family="media")
register(MP3, lambda p: 1.0 if p.startswith(b"ID3") else 0.0, priority=10)
```

**重要教训**：新增某一家族时，同家族其它成员也要一并登记，否则只装图片规则时
会把所有 `.md/.js` 判成冒名者（真踩过）。

## 提醒用户的话术

签名校验只看头尾，不等于完整解码；要查内部损坏必须加 `--deep`。给出"全部正常"结论时带上这句，避免过度承诺。

另有两份文件可直接指给用户：`项目介绍.html`（图文介绍）、`本次处理结果.txt`（最新一轮交付说明与现况）。
