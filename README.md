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

在「编辑 → 设置 → Codex HJFY」的下拉框选择模型。选择会自动保存，并与「工具 → Codex HJFY · 翻译模型」同步。桌面版在右上角选择，单独保存设置。

两个入口使用同一套原生 Codex 调用逻辑。启动时优先通过 `codex app-server` 的 `model/list` 查询支持 Low 的可见模型，失败时回退到本机 Codex 缓存。翻译由 `codex exec` 执行，默认使用 `gpt-6-luna`，不可用时选择列表首项。切换模型不会重译已有的 Zotero 中文附件。

## 翻译流程

插件和桌面版共享 [翻译逻辑与提示词](src/paper_translation.py)。本项目使用 [HJFY 的开源编译引擎](https://github.com/nwind/hjfy-pdflatex/blob/main/README_zh.md)，参考 [TeXlate](https://github.com/WncFht/texlate) 公开描述的段落级翻译思路。模型调用、术语分析及校对均为本项目实现，未使用 HJFY 网站的私有模型或词库。

1. arXiv 源码按入口文件及可解析的引用顺序组织。[文本提取器](src/tex_segments.py) 将公式、引用、宏参数等与正文分离。部分行内格式用标记表示，保留句子上下文。普通 PDF 采用文本框提取和原位排版。
2. 去除标记后的源文本达到 1200 字符时，先根据开头、分散抽样的正文和高频短语归纳研究主题，并选择最多 32 个术语。短文本在翻译中直接提取术语。两个流程都不预设特定学科的译法。
3. 每批以约 7800 字符、60 个文本块为目标上限，附带当前论文的主题、开头、已有术语和前一批末段的对照语境。术语只在本篇复用，最多积累 64 个。缓存按模型和实际请求内容隔离。
4. 校验返回的文本块编号、非空译文及 TeX 保护标记。从 1.6.1 开始，若个别 TeX 文本块丢失、重复或打乱标记，程序会保留已通过的块，固定异常块的原始标记，只重新翻译标记之间的文本，再校验整批。若仍无法通过或 JSON 不能解析，会重试该批一次，持续失败时停止并保留诊断。长文另对开头最多 12 个文本块（目标 2200 字符）进行一次校对，若校对输出未通过检查则保留原译。术语分析和校对在缓存未命中时会额外使用 Codex 额度。
5. 还原源码、核对引用并用 HJFY 编译。普通 PDF 则将译文写回原文本框。中间结果和每篇论文的术语表位于 `%LOCALAPPDATA%\LunaPaper\data\work\<任务目录>\batches\glossary.json`。日志和缓存可能包含论文原文，请勿公开。

复杂自定义宏中嵌入的正文可能保留原文，自动校验也不能证明译文语义完全正确。旧 PDF 仍优先复用。如需对比新旧译法，请用未翻译的论文，或在桌面端确认旧 PDF 已保存，移除对应队列记录后再选择另一模型重新提交。

一次提交会自动完成上述步骤，内部可能有多次 Codex 请求。程序会保护排版指令中的 `\vbox to` 和 `\hbox spread` 等关键字。局部补译会产生额外调用，切分后的句子仍可能不够自然。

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
- 「译文索引.html」可离线搜索标题、来源、模型和文件名。标题从译稿首页自动提取，可能不准确。每次生成译文或从桌面端点「译文库」都会更新索引。
- 同一编号、版本和模型共用一个输出路径。请保留原有路径和文件名，方便历史任务与插件查找译稿。
- 旧版 outputs 的 PDF 优先使用硬链接迁移，原路径仍可用。硬链接不是备份，直接修改一份也会影响另一份。Zotero 已导入的附件由 Zotero 独立管理，删除或替换本地译文不会同步修改附件。
- 只在本机生成索引。分享时请单独发送需要的 PDF，避免附带完整阅读记录。

## 开发

运行 `py -3.12 package.py` 打包 XPI。桌面版打包需要 pip 内置的 distlib 启动器。Node.js 仅用于 JavaScript 测试，运行 `node --test test_plugin.cjs` 测试插件逻辑。独立桌面版仍可用，详见 [桌面版说明](DESKTOP.md)。
