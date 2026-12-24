# Codex HJFY

Windows 上的独立 Zotero 10 插件。通过 arXiv 编号或链接保存论文，用本机 Codex CLI 翻译 LaTeX 源码，再用 [hjfy-pdflatex](https://github.com/nwind/hjfy-pdflatex) 编译中文 PDF。无需分屏插件或 Zotero 本地 HTTP API。

## 运行环境

| 组件 | 用途与安装要求 |
| --- | --- |
| Windows x64、Zotero 10 | 使用 Zotero 插件或从桌面版自动归档 arXiv 论文。桌面版单独翻译不要求启动 Zotero。 |
| Python 3.12 x64 | 安装 Python Launcher、pip。插件通过 `py -3.12` 运行。桌面版还需 Tcl/Tk。 |
| 原生 Codex | 已登录的 Windows Codex 桌面应用内置 CLI，或 PATH 中的 `codex.exe` / `codex.cmd`。也可用 `HJFY_CODEX` 指定 CLI 可执行文件的绝对路径。无需在插件内填写 API Key。 |
| Python 依赖 | pywin32 用于进程管理和文件锁，PyMuPDF 用于 PDF 处理和标题提取，fonttools 用于桌面版 PDF 字体处理。见 [requirements.txt](requirements.txt)。 |
| PowerShell、curl.exe、网络 | 需要能访问 arXiv、GitHub Releases 和 Codex 服务。首次编译会自动下载并校验 [hjfy-pdflatex v0.1.4](https://github.com/nwind/hjfy-pdflatex/releases/tag/v0.1.4) 的 Windows x64 包。无需手动安装完整 TeX 发行版。 |

## 安装和检查

下载并解压仓库，在项目根目录打开 PowerShell，执行以下命令。安装依赖和运行插件必须使用同一个 Python 3.12 环境。

```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 check_env.py
```

[环境检查脚本](check_env.py) 检查 Python、依赖、Codex 登录状态和可用模型，不提交翻译。只下载 XPI 时，也可执行 `py -3.12 -m pip install pywin32 PyMuPDF fonttools`。本机验证版本为 Zotero 10.0.11、pywin32 312、PyMuPDF 1.28.2 和 fonttools 4.66.1。

1. 安装并登录 Codex。若更改了环境变量，请重启 Zotero。
2. 下载 [codex-hjfy.xpi](https://github.com/sakur7a/zotero-codex-hjfy/raw/refs/heads/main/codex-hjfy.xpi)。打开 Zotero 的「工具 → 插件」，在齿轮菜单中选择「从文件安装插件」。如已装旧版 Codex HJFY Paper，可单独移除旧版。HJFY Split Reader 可保留。
3. 打开「工具 → Codex HJFY · 导入并翻译 arXiv 论文…」，输入如 `2512.15603v1`、`https://arxiv.org/abs/2512.15603` 或 PDF 链接。一次输入一篇，翻译时保持 Zotero 运行。

## 选择模型

在导入论文时直接选择模型，提交后会保存选择。也可在「编辑 → 设置 → Codex HJFY」或「工具 → Codex HJFY · 翻译模型」中修改，两个入口自动同步。桌面版从输入框下方选择模型，单独保存设置。

两个入口使用同一套翻译引擎，默认选择 `gpt-6-luna`，推理强度为 Low。启动时优先读取一小时内更新的本机 Codex 模型列表。缓存过期、缺失或不包含当前选择时，按需启动 `codex app-server` 查询 `model/list`，查询后退出。仅列出可见且支持 Low 的模型。切换模型不会重译已有的 Zotero 中文附件。

每篇论文使用独立临时目录。每次翻译调用 [Codex 非交互模式](https://developers.openai.com/codex/noninteractive/)，通过 `exec --ephemeral --json` 运行独立的只读请求。CLI 支持时显式指定 `--no-daemon`，关闭记忆、网页搜索、子代理、插件及翻译用不到的工具。批次只通过程序提供的术语、摘要和上文衔接。翻译程序不保留常驻 Codex 进程，也不会关闭用户自行启动的 Codex。

1.8 起，用 [model_instructions_file](https://developers.openai.com/codex/config-reference/) 在本次 CLI 调用中加载[固定的学术翻译说明](src/codex_runtime.py)。论文和术语始终作为数据传入。程序不改写 Codex 的全局配置、账号或服务商。若本机配置已使用自定义指令文件，或设置了 `HJFY_NATIVE_INSTRUCTIONS=1`，沿用原指令。

## 翻译用量

- 提取正文后显示全新翻译的粗估区间。估算参考字数、保护标记和批次数，包含可能命中的服务端缓存输入，不设输出上限。额外补译、不同 CLI 版本或自定义指令会影响实际用量。
- Zotero 任务结束后，在「工具 → Codex HJFY · 上次翻译用量」查看结果。桌面版选中任务后点击「用量」。已有中文附件或成稿直接复用时无需调用模型。
- 总量为输入加输出。缓存输入已计入输入，推理已计入输出。另列的扣缓存口径为输入减缓存输入再加输出，不能据此换算订阅剩余额度。CLI 缺失的统计记作未返回。补译与重试按实际调用累计，时间含本次翻译和 PDF 构建，不含后续 Zotero 归档。
- 任务目录 `batches/usage.json` 保存该次运行的分阶段统计。桌面版还会将每次任务记录到日志旁的 `*.log.usage.json`。这些统计文件不含论文正文。任务中断时只能统计已返回的请求。

## AI 论文术语

1.7 版起，模型结合论文主题、原文搭配和文本位置选择术语。识别出的模型、方法、数据集名与版本号保持英文。AI 论文里常见的 token、prompt、embedding、logits、视觉 patch 等也优先保留，解释性文字和通用概念译成中文。[术语策略与个人偏好设置](TERMINOLOGY.md)

## 翻译流程

插件和桌面版共享 [翻译逻辑与提示词](src/paper_translation.py)。本项目使用 [HJFY 的开源编译引擎](https://github.com/nwind/hjfy-pdflatex/blob/main/README_zh.md)，参考 [TeXlate](https://github.com/WncFht/texlate) 公开描述的段落级翻译思路。模型调用、术语分析及校对均为本项目实现，未使用 HJFY 网站的私有模型或词库。

1. 读取 arXiv 源码，尽量按文件引用顺序组织。识别标题、摘要、图注、表格和章节。普通 PDF 根据字体、位置和分栏识别正文，保留图片、公式和参考文献区域。扫描件须先 OCR。
2. 源文本达到约 1200 字符时，根据开头、正文抽样、章节和搭配分析主题，初选最多 32 个稳定术语和 20 种有原文依据的用法。每篇论文重新建立词表。短文仍使用相关的 AI 术语提示和专名保护。
3. 按 9600 字符、60 个文本块和 140 个保护标记控制批量，任一预算先到即换批，不拆分单个长段。保留必要的开头、上一批末段和当前批命中的术语。术语表随翻译更新，最多 64 个稳定术语。
4. 显式英文数量级使用十进制等值换算。凭原文核对数字和百分比，对识别出的专名、公式、行内符号和引用按标记回填。允许数量和单独变量随所指对象调整语序，结构标记与复杂公式仍按序校验。局部损坏时只补译问题块，符号密集的句子优先整段修复。
5. 对长文的标题、摘要和高风险正文片段做一次有预算上限的校对。短文若出现结论夸大或较长片段需要修复，也可能进入校对。校对要求逐一返回所有入选编号，保留原句时返回 `null`，修改时给出完整新句。对反复出现、存在不同译法的多词术语，在同一次请求中提供跨段例句。只有模型明确选中具体段落、原文次数对应且通过约束检查时，才采用候选用词。通过检查后在临时副本中编译 TeX，普通 PDF 则回填文本框。

正文先把通过校验的段落写入 `batches/paragraphs.json`，再处理损坏或遗漏的段落。恢复时校验模型、提示、原文、上下文、词义和标记，并重新检查译文。完整响应无法解析时可能需要重发该次请求。开发者可为单次任务设置 `HJFY_FRESH=1` 跳过本地术语分析、正文、补译和校对结果的读取。此开关不控制服务端缓存，也不改变已有 Zotero 附件和成稿的优先复用规则。对比测试应使用独立的空输出目录。

一次提交可包含多次 Codex 请求，包括术语分析、正文翻译、必要的修复和复核。程序不保证所有自定义宏、特殊版式和一词多义都能准确处理。已有译稿优先复用，旧文件不会自动重译。

可在 %LOCALAPPDATA%\\LunaPaper\\data\\work 下对应任务的 batches 子目录查看 glossary.json 和 quality.json。后者包含命中术语、保护数量、抽查段落、拒绝的改动、请求数等信息，不是翻译质量评分。日志和缓存可能包含原文，请不要公开。

## 中文强调字体

LaTeX 译稿使用思源宋体 CN 时，1.7.1 起会为中文强调文字选用同系列 Medium，缺少时依次尝试 SemiBold、Bold。英文斜体和数学公式继续交给原模板处理。原始 TeX 的强调命令保持不变。

字体文件可放在 Windows 用户字体目录、系统字体目录或 %LOCALAPPDATA%\LunaPaper\data\fonts 下，文件名如 SourceHanSerifCN-Regular.otf 和 SourceHanSerifCN-Medium.otf。可从 [Adobe 思源宋体](https://github.com/adobe-fonts/source-han-serif/tree/release/SubsetOTF/CN) 获取。字体未打包进插件。已设置的 HJFY_CJK_ITALIC 优先；使用其他正文字族时沿用原有配置。

## 与浏览器 Connector 配合

- 已保存的论文按编号匹配个人库中的 URL、DOI、Archive ID 和 Extra 等字段。匹配时忽略版本号，保留已有条目、笔记和附件。多条命中时请先选中目标条目。
- 未匹配时读取 arXiv 标题、作者和日期，创建预印本条目，并加入当前选中的个人分类。只操作「我的文库」。
- 先补原文，再补译文。已有可用 PDF 会按标题、文件名和来源识别，未知版本的原文默认复用。若论文只有补充材料且文件名未标明，可能被当作原文。无法从元数据识别编号的条目可能重复创建。
- 复用相同编号、相同模型的本地译稿，兼容旧版 Luna 缓存。翻译失败后可再次输入，保留已成功导入的原文。无 LaTeX 源码的论文暂不支持翻译。
- 仅处理可信论文。翻译会向 Codex 发送论文内容并使用个人额度。缓存和失败日志位于 `%LOCALAPPDATA%\LunaPaper`。

## 桌面客户端归档

从 1.2 版起，运行 Zotero 并启用本插件后，[Codex HJFY.exe](DESKTOP.md) 可以自动归档 arXiv 译稿。后台任务仅写入个人文库，缺少条目时创建预印本，复用 Connector 原文及已生成的译稿。归档不会再次调用模型。

## 译文库

1.3 版起，桌面客户端和插件共用 `%USERPROFILE%\Documents\Codex HJFY`。桌面端点「译文库」搜索或点「打开文件夹」浏览文件。Zotero 中选择「工具 → Codex HJFY · 打开译文库」。

- `arXiv/<编号>/` 按不带版本号的编号归组，文件名保留版本和模型。普通 PDF 译文放在「本地 PDF」。
- 「译文索引.html」可离线搜索标题、来源、模型和文件名。相同 arXiv 编号的多个译稿默认折叠，点「另有 … 份译稿」可展开。支持按模型、来源筛选和按标题或日期排序。标题从译稿首页自动提取，可能不准确。每次生成译文或从桌面端点「译文库」都会更新索引。
- 同一编号、版本和模型共用一个输出路径。请保留原有路径和文件名，方便历史任务与插件查找译稿。
- 旧版 outputs 的 PDF 优先使用硬链接迁移，原路径仍可用。硬链接不是备份，直接修改一份也会影响另一份。Zotero 已导入的附件由 Zotero 独立管理，删除或替换本地译文不会同步修改附件。
- 只在本机生成索引。分享时请单独发送需要的 PDF，避免附带完整阅读记录。

## 开发

运行 `py -3.12 package.py` 打包 XPI。桌面版打包需要 pip 内置的 distlib 启动器。Node.js 仅用于 JavaScript 测试。运行 `py -3.12 -m unittest discover` 检查翻译、归档和译文库，运行 `node --test test_plugin.cjs` 测试插件逻辑。独立桌面版仍可用，详见 [桌面版说明](DESKTOP.md)。
