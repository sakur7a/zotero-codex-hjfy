# Codex HJFY

Codex HJFY 的 Windows 桌面客户端。粘贴 arXiv 编号或链接，用本机 Codex CLI 翻译论文源码，再由 [hjfy-pdflatex](https://github.com/nwind/hjfy-pdflatex) 编译中文 PDF。归档 arXiv 论文时优先复用 Zotero 10 条目，缺少时自动新建。

## 运行

先按 [运行环境](README.md#运行环境) 检查依赖。在 Windows 上安装带 Tk 的 Python 3.12，登录 Codex CLI，确认账号可使用所选模型。在项目目录运行 `py -3.12 -m pip install -r requirements.txt`，然后双击 `Codex-HJFY.cmd`。也可以运行 `py -3.12 src`。

用 `py -3.12 package_desktop.py` 生成本机使用的 `Codex HJFY.exe`。启动器依赖打包时的 Python 安装路径。输入框下方可选择本机 Codex 中支持 Low 的模型，选择会自动保存，对接下来启动的任务生效。插件和桌面版各自保存选择。

1. 粘贴编号（如 2610.18933）、arXiv 摘要或 PDF 链接，每行一篇。按回车加入队列。
2. 首次编译会下载并校验 HJFY 引擎。翻译会向 Codex 发送论文内容并使用个人额度，请只处理可信来源和允许提交的论文。
3. 安装并启用 [Codex HJFY 1.3 或更高版本](./codex-hjfy.xpi)，保持 Zotero 10 运行。开启「自动归档到 Zotero」。桌面端通过本机文件把 arXiv 编号和译稿文件名交给插件，不需要开启 Zotero 本地 HTTP API。
4. 插件在个人文库中按 arXiv 编号匹配，保留 Connector 已保存的条目和原文。缺少条目时建立预印本，补齐原文和中文 PDF。后台归档不会切换当前阅读页。多条匹配时，请选中目标条目后重试。
5. 已完成的历史任务可点「添加到 Zotero」。启用自动归档时，重新输入队列里同一编号也会复用已有译稿核对附件。Zotero 未启动时，本地译稿保留，打开 Zotero 后手动重试。

从 1.8.1 起，队列按最新加入的任务优先显示，支持按「进行中」「已完成」「待处理」筛选。回车提交，Shift + 回车换行。点击「详情」查看完整标题和任务信息，「移除记录」仅从队列移除，不删除译文。

界面启动时跟随 Windows 应用主题。也可在启动前设置环境变量 `HJFY_THEME=light` 或 `HJFY_THEME=dark` 指定配色。

选中队列中的新任务可查看预估和实测用量。点击「用量」查看输入、缓存、输出、推理、各阶段耗时和补译次数。重试会单独记录用量，并复用仍符合原文和上下文的有效段落。旧版历史任务没有用量数据。

每篇论文的请求顺序执行，机器资源紧张时可把「并行篇数」设为 1。程序不保留常驻 Codex 翻译进程。详见[翻译用量](README.md#翻译用量)。

普通本地 PDF 和不带 arXiv 编号的链接仍走原有匹配流程，需启用 Zotero 本地 API，不会自动创建文献。

译文统一保存在 [译文库](README.md#译文库)，沿用 `%LOCALAPPDATA%\LunaPaper` 下的设置、队列和缓存。运行 `py -3.12 test_archive.py` 测试输入解析和条目匹配，不会写入真实文献库。
