# Codex HJFY

Windows 上的独立 Zotero 10 插件。通过 arXiv 编号或链接保存论文，用本机 Codex CLI 翻译 LaTeX 源码，再用 [hjfy-pdflatex](https://github.com/nwind/hjfy-pdflatex) 编译中文 PDF。无需分屏插件或 Zotero 本地 HTTP API。

## 安装和使用

1. 安装 Python 3.12（含 Windows Python Launcher），运行 `py -3.12 -m pip install pywin32`。登录本机 Codex，确认账号可使用所选模型。首次编译会下载并校验 HJFY 引擎。
2. 在 Zotero 的「工具 → 插件」中打开齿轮菜单，选择「从文件安装插件」，选中 [codex-hjfy.xpi](./codex-hjfy.xpi)。
3. 选择「工具 → Codex HJFY · 导入并翻译 arXiv 论文…」，输入如 `2512.15603v1`、`https://arxiv.org/abs/2512.15603` 或 PDF 链接。一次输入一篇，翻译时保持 Zotero 运行。

## 选择模型

在「工具 → Codex HJFY · 翻译模型」中选择。插件与桌面版分别保存选择，默认使用 `gpt-6-luna`，推理强度为 Low。启动时读取本机 Codex 模型缓存，只列出可见且支持 Low 的模型。切换模型不会重译 Zotero 已有的中文附件。需要测试另一模型时，可选择一篇尚未翻译的论文。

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

运行 `py -3.12 package.py` 打包，运行 `node --test test_plugin.cjs` 测试插件逻辑。独立桌面版仍可用，详见 [桌面版说明](DESKTOP.md)。
