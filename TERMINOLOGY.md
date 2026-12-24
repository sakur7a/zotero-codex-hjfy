# AI 论文的术语与专名

Zotero 插件及桌面客户端共用同一套逻辑。无需设置，模型选择仍由各客户端保存。

## 三种处理方式

| 对象 | 处理方式 | 例子 |
| --- | --- | --- |
| 方法、模型、数据集、基准及指标名称 | 对识别出的名称保留原文、大小写与版本号，翻译周围的解释 | LoRA、AdamW、ViT-B/16、F1、mAP |
| 研究者常用的英文行话 | 结合上下文保留英文。中文量词后一般用单数形式 | 训练使用 275 万个 token。视觉编码器把图像切成 patch。 |
| 通用概念 | 以论文定义和句子中的含义选中文译法，优先看完整搭配 | multi-head attention → 多头注意力，classification head → 分类头 |

英文保留规则在 [verbatim.tsv](src/verbatim.tsv)，其余用词建议在 [ai_terms.tsv](src/ai_terms.tsv)。没有用全局字符串替换把同一个英文词固定成一种译法。术语表里的注释是给模型的判断依据，不会当作括注直接插入正文。

- token、tokenizer、prompt、embedding、logit、logits、视觉 patch 等在识别为 AI 的语境中保留。凭据、软件修复、普通英语动词等场景采用不同处理。
- mixed precision 指混合精度。分类指标 precision、recall、accuracy 则分别指精确率、召回率、准确率。百分比与百分点不能混用。
- inference 描述模型运行时通常译为推理，统计学中的 statistical inference 译为统计推断。reasoning 描述推理能力或过程，不能与计算耗时混为一谈。
- agent 在决策系统中通常是智能体。policy 可能是智能体的策略，也可能是现实政策。open-weight 描述权重可获取的情况，不自动推断软件许可证。
- 对名称的识别综合本机规则、拼写、首次定义、论文术语分析及简单的无参 TeX 宏。命名看起来像普通词且缺乏定义时，仍有漏识别的可能。

## 个性化

可在用户的译文库根目录创建 UTF-8 编码的 **术语表.json**，路径为 `%USERPROFILE%\Documents\Codex HJFY\术语表.json`。按英文短语填写，尽量具体。以下仅为格式示例。

    {
      "classification precision": "分类查准率",
      "reward model": "奖励模型",
      "latent code": "latent code"
    }

设为完全相同的原文可要求保留该词。其他值作为优先译法提示，不强制逐字替换。建议使用短语而非多义单词，以免在不适合的语境中生效。最多 1000 项，每项不超过 100 字符。不要写入凭据或无关信息。程序只将当前论文中匹配到的偏好作为提示，不上传整份个人词表。

新提交的翻译读取当前配置。已归档的 PDF 不会被设置变更覆盖。扩展内置词库时在 TSV 文件按制表符增加行，更新 XPI 和 EXE 都需要重新打包。

## 术语参照与差异

本项目独立编写了术语建议和处理规则。抽查 [HJFY 的 ViT 预览](https://hjfy.top/arxiv/2010.11929)、[CLIP 预览](https://hjfy.top/arxiv/2103.00020)、[LoRA 预览](https://hjfy.top/arxiv/2106.09685) 和 [DeepSeek-R1 预览](https://hjfy.top/arxiv/2501.12948) 可见，不同译稿中英文的保留程度会变化。本项目默认更多保留上述研究行话。翻译时不调用网站，也不下载它的译文或使用私有词库。

以下材料可用于核对概念与惯用译法。不同领域有不同写法，优先遵循论文中的定义。

- [Google 机器学习速成课程 · 分类指标](https://developers.google.com/machine-learning/crash-course/classification/accuracy-precision-recall?hl=zh-cn)
- [动手学深度学习 · 自注意力与多头注意力](https://zh.d2l.ai/chapter_attention-mechanisms/multihead-attention.html) 和 [目标检测与边界框](https://zh.d2l.ai/chapter_computer-vision/bounding-box.html)
- [Hugging Face · Transformers 微调](https://huggingface.co/docs/transformers/zh/training)、[PEFT](https://huggingface.co/docs/peft/zh/index) 和 [Diffusers 图像修复](https://huggingface.co/docs/diffusers/zh/api/pipelines/stable_diffusion/inpaint)
- [PyTorch · Activation checkpointing](https://docs.pytorch.org/docs/main/utils/checkpoint.html) 和 [Hugging Face · KV 缓存策略](https://huggingface.co/docs/transformers/zh/kv_cache)
- [Microsoft Learn · 检索增强生成](https://learn.microsoft.com/zh-cn/azure/foundry/concepts/retrieval-augmented-generation) 和 [Anthropic · Building effective agents](https://www.anthropic.com/research/building-effective-agents)
