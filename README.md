<p align="center">
  <img src="assets/mark64.png" width="56" height="56" alt="">
</p>

<h1 align="center">Codex HJFY</h1>

<p align="center">
  输入 arXiv 编号或链接，生成简体中文 PDF，把原文和译文归档到同一条 Zotero 文献。
</p>

<p align="center">
  <a href="https://github.com/sakur7a/zotero-codex-hjfy/raw/refs/heads/main/codex-hjfy.xpi"><strong>下载 Zotero 插件</strong></a> ·
  <a href="https://github.com/sakur7a/zotero-codex-hjfy/archive/refs/heads/main.zip"><strong>下载完整项目</strong></a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#常见问题">常见问题</a>
</p>

<p align="center">
  <img src="docs/images/zotero-import.png" width="428" alt="Zotero 导入窗口，可输入 arXiv 编号或链接并选择 Codex 模型">
</p>

Codex HJFY 是 Windows 上的独立 Zotero 10 插件，适用于**提供 LaTeX 源码的 arXiv 论文**。本机已登录的 Codex CLI 负责翻译，[hjfy-pdflatex](https://github.com/nwind/hjfy-pdflatex) 在本地编译，尽量保留原有的公式、图表、引用和排版。

**已经用 Zotero Connector 收藏了论文？** 在插件里提交同一篇论文的链接即可。插件会复用匹配的条目和原文，补上缺少的译文。无需分屏插件或 Zotero 本地 HTTP API。

## 快速开始

首次使用请先准备下列环境。翻译单篇论文可直接用 [Zotero 插件](#翻译第一篇论文)，多篇论文可加入[桌面翻译队列](#桌面版批量翻译)。

> **提交前请确认**　翻译会把提取的论文内容发送给 Codex，并使用当前账号的额度。只处理可信且允许提交的论文。查看[单篇论文的用量实测](#翻译用量)。

### 运行环境

- **Windows x64、Python 3.12 x64**。安装 [Python 3.12](https://www.python.org/downloads/release/python-31210/) 时保留 Python Launcher 和 pip。桌面版还需要 Tcl/Tk。插件通过 `py -3.12` 调用解释器。
- **已登录的 [Codex CLI](https://developers.openai.com/codex/cli/)**。可用 Windows Codex 应用内置的 CLI，也可用 `PATH` 中的 `codex.exe` 或 `codex.cmd`。插件内无需另填 API Key。
- **LaTeX 环境**。安装 [TeX Live](https://www.tug.org/texlive/windows.html) 或 [TinyTeX](https://github.com/rstudio/tinytex-releases)，确保 `pdflatex` 和 `kpsewhich` 在 `PATH` 中。部分论文还需要 `bibtex`。首次编译会自动下载并校验 [HJFY 引擎 v0.1.4](https://github.com/nwind/hjfy-pdflatex/releases/tag/v0.1.4)，引擎会[复用本机的 TeX 格式和宏包](https://github.com/nwind/hjfy-pdflatex/blob/v0.1.4/README_zh.md)。
- **Zotero 插件用户**需安装 [Zotero 10](https://www.zotero.org/download/)。仅在桌面版生成本地译稿时无需启动 Zotero。

运行期间会用到 PowerShell 和 `curl.exe`。请确保能访问 Codex、arXiv 和 GitHub Releases。修改环境变量后，重启 Zotero 和桌面客户端。

### 安装和检查

下载[完整项目 ZIP](https://github.com/sakur7a/zotero-codex-hjfy/archive/refs/heads/main.zip) 并解压。在包含 `requirements.txt` 的目录打开 PowerShell，运行以下命令。

```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 check_env.py
```

如果只下载了 [codex-hjfy.xpi](https://github.com/sakur7a/zotero-codex-hjfy/raw/refs/heads/main/codex-hjfy.xpi)，可直接运行 `py -3.12 -m pip install pywin32 PyMuPDF fonttools`。

[环境检查脚本](check_env.py) 检查 Python、依赖、Codex 登录状态和可用模型，不提交翻译。用下面两行另行检查 TeX，第一行应列出命令位置，第二行应返回 `article.cls` 的路径。

```powershell
Get-Command pdflatex, kpsewhich, bibtex
kpsewhich article.cls
```

### 翻译第一篇论文

1. 在 Zotero 打开 **工具 → 插件**，将 `codex-hjfy.xpi` [拖入插件窗口](https://www.zotero.org/support/plugins)，或从齿轮菜单选择「从文件安装插件」。
2. 在「我的文库」中选中希望存放新条目的分类，打开 **工具 → Codex HJFY · 导入并翻译 arXiv 论文…**。
3. 输入编号或摘要页链接，选择模型后点击 **导入并翻译**。每次提交一篇，翻译期间请保持 Zotero 运行。
4. 提示「原文和译文已就绪」后，展开文献条目，查看原文和中文 PDF。中文译稿也会保存在[本地译文库](#译文库)。

下面两种写法任选其一。需要指定版本时，保留编号末尾的 `v2` 等版本号。

```text
2603.16098v2
https://arxiv.org/abs/2603.16098v2
```

## 与浏览器 Connector 配合

Connector 负责收藏。需要翻译时，再从插件菜单提交编号或链接。插件只在个人文库中匹配文献。

| 当前文库状态 | 插件如何处理 |
| --- | --- |
| 没有匹配条目 | 读取 arXiv 元数据，创建预印本条目，依次添加原文和译文 |
| 已有条目和原文 | 保留原条目、笔记和附件，仅补译文 |
| 已有中文附件 | 复用可识别的译文，补齐缺失的原文。切换模型不会覆盖旧附件 |
| 多个条目匹配同一编号 | 在 Zotero 中单选需要归档的条目，再提交一次 |

条目匹配会检查 URL、DOI、Archive ID、Extra 等字段，忽略 arXiv 版本号。附件会另行核对文件名、标题、来源和可识别的版本。缺少编号的条目可能无法匹配，版本未知的原文可能被复用，未标明用途的补充材料也可能被当作原文。

## 桌面版批量翻译

完成[安装和检查](#安装和检查)后，双击项目中的 `Codex-HJFY.cmd`，或在项目根目录运行 `py -3.12 src`。每行输入一篇，按 **Enter** 加入队列，按 **Shift + Enter** 换行。可用「待处理」筛选失败或暂停的任务。

例如，将下面两行一起粘贴到输入框，再点击「加入队列」。

```text
1706.03762
https://arxiv.org/abs/1810.04805
```

- **自动归档**　运行 Zotero、启用本插件，在桌面版打开「自动归档到 Zotero」。如果翻译完成时 Zotero 未运行，稍后选中任务，点击「添加到 Zotero」即可，无需重新翻译。
- **控制并行数**　同一篇论文的各阶段按顺序执行。「并行」控制同时翻译的论文数。希望降低资源占用时，可设为 1 篇。
- **生成 EXE**　运行 `py -3.12 package_desktop.py`。生成的启动器依赖打包时的 Python 安装路径，换电脑后请重新打包。[桌面版完整说明](DESKTOP.md)

## 译文库

在 Zotero 选择 **工具 → Codex HJFY · 打开译文库**，或点击桌面版右上角的「译文库」。两个入口共用 `%USERPROFILE%\Documents\Codex HJFY`。

```text
Codex HJFY/
├── arXiv/
│   └── 2603.16098/
│       └── 2603.16098v2-luna-zh.pdf
├── 译文索引.html
└── 术语表.json          （可选，自己创建）
```

索引可离线搜索标题、编号、模型和文件名，支持按来源和模型筛选、按日期或标题排序。同一 arXiv 编号的译稿默认折叠，点击标题下方的版本数即可展开。

同一编号、版本和模型共用输出路径。请保留文件名和目录，便于复用。Zotero 导入的是独立附件，修改本地 PDF 不会同步更新已导入的附件。索引包含阅读记录，分享译稿时建议只发送对应的 PDF。

## 选择模型

插件可在导入框、**编辑 → 设置 → Codex HJFY** 或「工具 → Codex HJFY · 翻译模型」中选择模型。插件内的选择会同步，桌面版单独保存。默认模型为 `gpt-6-luna`，推理强度为 Low，可选项以本机 Codex 返回的列表为准。

<details>
<summary>模型发现、上下文隔离与 CLI 配置</summary>

程序优先读取一小时内更新的本机模型列表。缓存过期、缺失或不含当前模型时，按需启动 `codex app-server`，查询 `model/list` 后退出。程序不保留常驻翻译进程。

每篇论文使用独立临时目录。每次请求用 [Codex 非交互模式](https://developers.openai.com/codex/noninteractive/) 的 `exec --ephemeral --json` 和只读沙箱。CLI 支持时启用 `--no-daemon`，关闭记忆、网页搜索、子代理和无关工具。程序通过摘要、命中术语和上一批末段衔接上下文。

本次调用通过 [model_instructions_file](https://developers.openai.com/codex/config-reference/) 加载[学术翻译说明](src/codex_runtime.py)，不改写全局配置。若本机已配置自定义指令文件，或设置 `HJFY_NATIVE_INSTRUCTIONS=1`，则沿用原指令。

</details>

## AI 论文术语

识别出的模型、方法、数据集名和版本号保留原文。AI 语境中的 token、prompt、embedding、logits 和视觉 patch 等也优先保留英文。其他词根据上下文翻译，例如 `multi-head attention` 译为「多头注意力」，`classification head` 译为「分类头」。

可以在译文库根目录创建 UTF-8 编码的 `术语表.json`，为后续翻译指定个人偏好。两个客户端共用此文件，只将当前论文命中的词条作为提示发送给模型。

```json
{
  "reward model": "奖励模型",
  "inference latency": "推理时延"
}
```

[术语策略与格式要求](TERMINOLOGY.md) · [内置 AI 术语表](src/ai_terms.tsv) · [英文保留规则](src/verbatim.tsv)

## 翻译用量

Zotero 中打开 **工具 → Codex HJFY · 上次翻译用量**。桌面版选中任务后点击 **用量**，可查看各阶段调用次数、耗时和 token。提取正文后显示的是全新翻译的估算区间，实际值以 CLI 返回的统计为准。

总量等于输入加输出。缓存输入和推理输出分别计入输入与输出，不重复相加。扣除缓存后的数字不能直接换算为订阅额度。

<details>
<summary>实测示例 · LICA 全文翻译用了多少 token？</summary>

使用 v1.8.0 和 `gpt-6-luna`（Low）翻译 [LICA v2](https://arxiv.org/abs/2603.16098v2)，生成 12 页中文 PDF。测试从已备好的源码、字体和编译器开始，不读取旧译文、术语分析或校对缓存。一次术语分析、四批正文、一次校对，共 6 次调用，无补译或重试。

| 统计项 | 单次实测 |
| --- | ---: |
| 输入（其中 13,056 为服务端缓存输入） | 56,803 token |
| 输出（其中 99 为推理输出） | 11,823 token |
| 输入与输出合计 | **68,626 token** |
| 未缓存输入加输出 | 55,570 token |
| 翻译与编译 | 约 4 分 47 秒 |

[查看分阶段用量截图](docs/images/usage.png)

这是单篇论文的一次运行，不含下载和 Zotero 归档时间。正文密度、公式、模型、缓存命中及重试都会影响结果。

</details>

## 常见问题

| 现象 | 建议操作 |
| --- | --- |
| 找不到 `py -3.12` 或提示缺少模块 | 确认已安装 Python Launcher 和 64 位 Python 3.12。用 `py -3.12 -m pip` 安装依赖，避免装到其他解释器中。 |
| 找不到 Codex 或模型列表为空 | 先运行 `py -3.12 check_env.py` 检查登录和可用模型。若 CLI 不在默认位置，将环境变量 `HJFY_CODEX` 设为可执行文件的绝对路径并重启客户端。 |
| 只有原文，没有译文 | 查看报错中的日志路径。若 arXiv 未提供可用源码，插件只能保留原文。若下载或编译中断，解决问题后重新提交同一编号。 |
| 编译提示缺少 `.sty`、`.cls` 或 `bibtex` | 检查 TeX 环境，按编译日志补齐对应宏包或 BibTeX。环境检查通过不保证特定论文能编译。 |
| 改了模型或术语表，旧译文没变化 | 设置用于新翻译。插件优先复用已有中文附件和同版本、同模型的有效本地译稿。 |
| 桌面版已生成 PDF，但归档失败 | 确认 Zotero 正在运行且已启用本插件。选中任务后用「添加到 Zotero」重试。 |

<details>
<summary>字体、缓存与日志位置</summary>

**中文强调字体**　使用思源宋体 CN 时，程序优先使用同系列 Medium 处理中文强调，缺少时依次尝试 SemiBold、Bold。英文斜体与数学公式沿用模板。字体不随插件分发，可从 [Adobe 思源宋体](https://github.com/adobe-fonts/source-han-serif/tree/release/SubsetOTF/CN) 获取。将 `SourceHanSerifCN-Regular.otf`、`SourceHanSerifCN-Medium.otf` 等放到 Windows 用户字体目录、系统字体目录或 `%LOCALAPPDATA%\LunaPaper\data\fonts`。已设置的 `HJFY_CJK_ITALIC` 优先。

**任务记录**　打开 `%LOCALAPPDATA%\LunaPaper\data\work` 下对应任务的目录。排查问题时先看错误提示或桌面版的「日志」。日志、源码与翻译缓存可能含论文内容，请勿直接公开。

| 相对路径 | 内容 |
| --- | --- |
| `build-logs/` | LaTeX 编译和参考文献处理日志 |
| `batches/glossary.json` | 该篇论文的术语表 |
| `batches/paragraphs.json` | 已通过校验的段落断点 |
| `batches/quality.json` | 专名保护、复核选择和拒绝修改记录，不代表质量评分 |
| `batches/usage.json` | 本次运行的分阶段用量，缺失数据标为未返回 |

桌面版每次运行还会在任务日志旁写入 `*.log.usage.json`。已中断的任务只能统计完成回传的调用。旧版 `outputs` 里的 PDF 可能通过硬链接迁入译文库，两个路径可能指向同一份文件。

</details>

## 翻译流程

[翻译引擎与提示词](src/paper_translation.py) 由插件和桌面版共用。Codex 负责翻译与校对，[HJFY 开源编译器](https://github.com/nwind/hjfy-pdflatex) 负责 LaTeX 排版。项目参考了 [TeXlate](https://github.com/WncFht/texlate) 的段落级翻译思路，术语分析和校验逻辑在本仓库实现，不调用 HJFY 网站的翻译服务。

1. **提取正文。** 按源码引用顺序识别标题、摘要、章节、图注和表格。
2. **建立术语表。** 正文达到约 1,200 字符后，结合开头、章节与正文抽样分析主题和词义。短文也会应用相关术语与专名保护。
3. **分批翻译。** 以 9,600 字符、60 个文本块或 140 个保护标记为批次预算，优先保留完整段落。每批只带入相关术语和必要上下文。
4. **校验并保存断点。** 核对数字、单位、专名、公式、引用和结构标记。先保存通过的段落，再补译问题块。整次响应无法解析时可能重发该请求。
5. **复核与生成 PDF。** 重点检查标题、摘要和高风险片段中的术语、否定、比较与数量关系。校对修改按块验收。最后在临时副本中编译 LaTeX，生成中文译稿。

复杂宏、特殊版式与多义词仍可能出错。引用具体数字、公式或结论前，请对照原文。图像内嵌的文字通常保留原样。

## 开发

在项目根目录运行以下命令。Python 测试使用本地样例，JavaScript 测试需要 Node.js。打包 EXE 需要 pip 内置的 distlib 启动器。

```powershell
py -3.12 -m unittest discover
node --test test_plugin.cjs
py -3.12 package.py
py -3.12 package_desktop.py
```

做无缓存对比时，请使用独立的空输出目录。单次任务设置 `HJFY_FRESH=1` 可跳过本地术语分析、段落与校对缓存的读取。它不控制服务端输入缓存，也不会覆盖 Zotero 已有附件或强制重译已有的本地译稿。
