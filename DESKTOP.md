# Codex HJFY

Codex HJFY 的 Windows 桌面客户端。粘贴 arXiv 编号或链接，用本机 Codex CLI 翻译论文源码，再由 [hjfy-pdflatex](https://github.com/nwind/hjfy-pdflatex) 编译中文 PDF。可将译文作为附件归档到 Zotero 10 已有条目。

## 运行

在 Windows 上安装带 Tk 的 Python 3.12，登录 Codex CLI，确认账号可使用所选模型。在项目目录运行 `py -3.12 -m pip install -r requirements.txt`，然后双击 `Codex-HJFY.cmd`。也可以运行 `py -3.12 src`。

用 `py -3.12 package_desktop.py` 生成本机使用的 `Codex HJFY.exe`。启动器依赖打包时的 Python 安装路径。右上角可选择本机 Codex 中支持 Low 的模型，选择会自动保存，对接下来启动的任务生效。插件和桌面版各自保存选择。

1. 粘贴编号（如 2610.18933）、arXiv 摘要或 PDF 链接，每行一篇。按回车加入队列。
2. 首次编译会下载并校验 HJFY 引擎。翻译会向 Codex 发送论文内容并使用个人额度，请只处理可信来源和允许提交的论文。
3. 如需归档，在 Zotero 设置的高级页面启用本地 API，保持 Zotero 运行。在翻译窗口勾选“自动归档到唯一匹配的 Zotero 条目”，首次写入按 Zotero 提示授权。
4. 只有唯一匹配时才自动添加中文附件。没有匹配或匹配多个条目时，请使用“添加到 Zotero”手动选择。程序不会新建文献条目。连接失败时译文保留在本地。

沿用 `%LOCALAPPDATA%\LunaPaper` 下的设置、队列和译文。运行 `py -3.12 test_archive.py` 测试输入解析和条目匹配，不会写入真实文献库。
