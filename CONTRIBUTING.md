# 参与贡献 · 这个项目有几条硬规矩

工具只做一件事：**判断文件的真实格式，并在你明确要求时改名**。改动之前请先读完这几条，
它们不是流程洁癖，每一条都是踩出来的。

## 一、改完代码，先跑自检

```bash
python -m fileguard selfcheck --refresh
```

- 必须看到 **11/11 全过**再提交。
- `--refresh` 会按当前文件重建完整性清单。**不加它会报「被改过」**——那是正确行为，
  不是 bug：清单不符可能是你改的，也可能是别人动过手脚，工具分不清就不该替你下结论。
- 第 1 项报差异、第 11 项报文档数字不对，都请改到绿为止。
- 第 10 项是 MCP 协议冒烟：改了 `mcp.py` 或工具定义后，它会自己起子进程握手验证。

## 二、文档里的数字，必须等于代码里的事实

README / `项目介绍.html` / `本次处理结果.txt` 的「现况」段里，格式数、探测器数、扩展名数、
文件数、自检项数，全部由 `fileguard/docs_audit.py` 逐条核对。数字变了就一起改文档——
**别改数字去迁就文档**。

改完可以直接只跑对账：

```bash
python tools/check_docs.py
```

## 三、所有文本文件必须是 LF

Windows 的 `write_text` 会悄悄把 `\n` 变成 `\r\n`。一旦 CRLF 进了仓库：

- `.sh` 的 shebang 变成 `/bin/bash^M`，mac / Linux 上报 `bad interpreter`，脚本根本不启动；
- 清单是逐字节 sha256，换行符一动整份变假红，而内容一个字都没错。

写文本请用它：

```bash
python tools/write_text_lf.py <文件>     # 单个
python tools/write_text_lf.py --all      # 全项目
```

## 四、加一个新格式

在 `fileguard/rules/` 里新建一个 `.py`，用 `register()` 声明：扩展名、家族、探测函数
（返回 0~1 的置信度）。主程序会自动发现，不用改任何入口。参考 `_template_example.py`。

规则必须**优先精确、其次宽泛**：`.ai` 内核是 PDF，AI 规则优先级要高于 PDF，否则每张
插画都会被劝着改名。加完跑一次 `selfcheck --refresh`，样本数字若变化要能解释为什么。

## 五、样本与第三方材料

- `tests/_samples*/` 是每次生成的，**不入库**；需要时跑 `tests/make_*.py`。
- `tests/real/` 的两个文件来自 Apache Tika（Apache-2.0），**不入库**，
  出处见 `tests/real/来源与许可.txt`；缺席时自检会把这一套记为「跳过」，不判失败。
- 别把任何二进制样本提交进仓库。

## 六、打包发布

```bash
python tools/make_zip.py
```

清单与压缩包**同源**（都从 `integrity.collect_files()` 来），产物在 `dist/`。
包外清单请和 zip 分两条渠道发给对方——同一条消息一起发，一起被换掉也能自洽。

## 七、提交前最后一眼

```bash
git status --porcelain     # 应为空或只含你明确要提交的文件
git push                   # 走 SSH，不需要任何关闭证书校验的开关
```

`.gitignore` 已经挡住 `dist/`、缓存、样本与第三方二进制。若发现它们出现在 `git status` 里，
先怀疑自己的路径，而不是去改 `.gitignore`。
