"""Offline acceptance criteria for the shared AI and general-purpose pipeline."""

import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from ai_terminology import TermIndex, custom_terms
from paper_context import parse_senses, context_for, readable, tex_roles
from paper_translation import translate_blocks
from quantities import pdf_quantities, signature
from tex_segments import extract, restore, hints, macro_names, valid_tokens
from translation_checks import validate_row
from verbatim import protect, unlock, paper_names
from layout import fit_layout


def tex_text(text, localize=True):
    parts = extract(text, localize=localize)
    return "".join(v if isinstance(v, str) else restore(v, v[0]) for v in parts)


class Counts(unittest.TestCase):
    def test_scale_and_precision(self):
        cases = {
            "0.25 million events": "25万 events",
            "4 thousand entries": "4000 entries",
            "48 thousand samples": "4.8万 samples",
            "2.75 million parameters": "275万 parameters",
            "1.2 billion tokens": "12亿 tokens",
            "1.20 billion dollars": "12.0亿 dollars",
            "20 trillion atoms": "20万亿 atoms",
            "0.035 trillion bytes": "350亿 bytes",
            "1,234.25 million": "12.3425亿",
            "50 Million km": "5000万 km",
            "0.000001 million units": "1 units",
            "0.120004 million images": "12.0004万 images",
            "2.2–3.5 million events": "220万至350万 events",
            "1 to 3 million": "100万至300万",
        }
        for src, expected in cases.items():
            with self.subTest(src=src):
                self.assertEqual(pdf_quantities(src), expected)
                self.assertEqual(tex_text(src), expected)
                self.assertEqual(tex_text(src, False), src)
        self.assertEqual(pdf_quantities("x 4 billion to 5 million."), "x 40亿 to 500万.")

    def test_protected_contexts(self):
        for src in [
            "65M, 70B, 512K, 2.8 GHz, 280 nm, 2.0e-4 million, 83.2%, 3/7, 2010-2022",
            "3 ± 0.5 million",
            "4 and 6 million",
            "6 millionths",
            "https://sample.test/doc/2million",
            "A 640x480 image at 1200 dpi",
            "The temperature was 310 K.",
        ]:
            self.assertEqual(pdf_quantities(src), src)
            self.assertEqual(tex_text(src), src)
        text = r"""% 4 million in a comment
\newcommand{\term}{3 million}
\section{Measurements}
We observed $2.5\text{ million}$ in \cite{four} with \url{https://x.y/a}.
\begin{verbatim}
12 million
\end{verbatim}
\begin{thebibliography}{9}
\bibitem{four} Counts exceeding 3 million.
\end{thebibliography}"""
        self.assertEqual(tex_text(text), text)

    def test_styled_count_is_one_unit(self):
        src = r"We used \textbf{3.5 million} examples and 1,230 tokens per example."
        self.assertEqual(
            tex_text(src), r"We used \textbf{350万} examples and 1,230 tokens per example."
        )
        block = next(p for p in extract(src, localize=True) if isinstance(p, tuple))
        self.assertEqual(hints(block)["[[N0]]"], "350万")
        self.assertTrue(valid_tokens(block[0], "每例有 [[N1]] 个词元，共 [[N0]] 个样本。"))
        self.assertFalse(valid_tokens(block[0], "只有 [[N0]] 个样本。"))
        self.assertFalse(valid_tokens("[[H0]] [[H1]]", "[[H1]] [[H0]]"))

    def test_equivalence_is_not_just_digit_matching(self):
        self.assertEqual(signature("3.75 million"), signature("375 万"))
        self.assertEqual(signature("25 percent"), signature("25%"))
        self.assertNotEqual(signature("2.5 percentage points"), signature("2.5%"))
        validate_row(
            "Up 6.5 percentage points, from 30% to 36.5%.",
            "从 30% 升至 36.5%，增加了 6.5 个百分点。",
            "pdf",
        )
        for dst in ["下降 3.1%", "下降 3.1 万", "下降 31 亿", "下降了"]:
            with self.assertRaises(ValueError):
                validate_row("Down 3.1 million", dst, "pdf")
        with self.assertRaises(ValueError):
            validate_row("Observed [[N0]] events", "共 [[N0]] 百万次", "tex", {"[[N0]]": "130万"})
        with self.assertRaises(ValueError):
            validate_row("Reduced by -4.5%", "变化 4.5%", "pdf")


class Vocabulary(unittest.TestCase):
    def setUp(self):
        self.texts = {
            "a": "We use mixed precision training of a vision transformer. Precision, recall and accuracy vary.",
            "b": "The causal inference procedure does not use model inference or chain-of-thought reasoning.",
            "c": "Multi-head self-attention, the classification head, and three attention heads.",
            "d": "Open-weight language models and open-source training software.",
        }
        self.index = TermIndex(self.texts, ())

    def test_compounds_do_not_impose_word_level_meanings(self):
        def lookup(key):
            return {w.lower(): e.zh for w, e in self.index.by_key[key].items()}

        self.assertTrue(self.index.ai)
        self.assertEqual(lookup("a")["mixed precision"], "混合精度")
        self.assertEqual(lookup("a")["precision"], "精确率")
        self.assertEqual(lookup("a")["accuracy"], "准确率")
        self.assertEqual(lookup("a")["recall"], "召回率")
        self.assertEqual(lookup("b")["causal inference"], "因果推断")
        self.assertEqual(lookup("b")["model inference"], "模型推理")
        self.assertNotIn("inference", lookup("b"))
        self.assertEqual(lookup("c")["classification head"], "分类头")
        self.assertEqual(lookup("c")["attention heads"], "注意力头")
        self.assertNotIn("self-attention", lookup("c"))
        self.assertEqual(lookup("d")["open-weight"], "开放权重")
        self.assertEqual(lookup("d")["open-source"], "开源")
        self.assertNotIn("recall", self.index.selected(["c"]))

    def test_ordinary_uses(self):
        text = {"1": "Agents of the bank discussed a change in policy. Prompt payment was required."}
        idx = TermIndex(text, ())
        self.assertFalse(idx.ai)
        self.assertFalse(idx.selected(text))
        self.assertEqual(protect(text, idx, [])[0], text)

    def test_false_matches_and_user_preference(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "terms.json"
            path.write_text(
                json.dumps({"inference latency": "推理时延", "other confidential term": "不发送"}),
                "utf8",
            )
            text = {"a": "Reduce inference latency in large language models."}
            idx = TermIndex(text, custom_terms(path))
            choice = idx.guide(text, {"glossary": {"Inference latency": "推理延迟"}})
            self.assertEqual(choice["preferred"], {"inference latency": "推理时延"})
            self.assertNotIn("other confidential term", repr(choice))
            self.assertFalse(choice["glossary"])

    def test_dynamic_senses_and_scope(self):
        texts = {"a": "A cold front reached the river bank.", "b": "The bank granted a loan."}
        senses = parse_senses(
            [
                {"phrase": "river bank", "zh": "河岸", "sense": "地理位置"},
                {"phrase": "absent phrase", "zh": "错误", "sense": "领域"},
                {"phrase": "bank", "zh": "银行", "sense": "过于宽泛"},
            ],
            " ".join(texts.values()),
        )
        self.assertEqual(len(senses), 1)
        self.assertFalse(context_for(["b"], texts, {}, senses, {})["phrase_senses"])
        self.assertFalse(context_for(["a"], texts, {}, senses, {"bank": "银行"})["glossary"])

    def test_preservation_in_context(self):
        text = {
            "1": "A language model used 64 tokens and three prompts to predict logits.",
            "2": "Use embeddings for image patches. A software patch is available.",
            "3": "This prompted a change. Send a prompt response, and rotate the access token.",
            "4": "Our algorithm TinyFoam and baseline ViT-B/16 use AdamW, LoRA and FlashAttention.",
            "5": "We introduce Novel Method-X, a benchmark for attention.",
            "6": "Segment Anything",
        }
        idx = TermIndex(text, ())
        masked, copies, literals = protect(text, idx, paper_names(text))
        self.assertEqual(list(copies["1"].values()), ["token", "prompt", "logits"])
        self.assertEqual(list(copies["2"].values()), ["embedding", "patch"])
        self.assertNotIn("3", copies)
        for term in ("TinyFoam", "ViT-B/16", "AdamW", "LoRA", "FlashAttention"):
            self.assertIn(term, copies["4"].values())
        self.assertIn("Novel Method-X", copies["5"].values())
        self.assertEqual(unlock(literals["6"], copies["6"]), "Segment Anything")
        self.assertEqual(
            unlock("图像[[V0]]送入[[V1]]。", {"[[V0]]": "patch", "[[V1]]": "ViT"}),
            "图像 patch 送入 ViT。",
        )
        for m in ("pdf", "tex"):
            with self.assertRaises(ValueError):
                validate_row(masked["1"], "不带保护标记", m)

    def test_definition_and_layout(self):
        s = r"""\newcommand{\netname}{\textsc{AirBench}\xspace}
\title{Fast evaluation}
\renewcommand{\maketitle}{\captionof{figure}{Model architecture}}
\begin{abstract}
We evaluate \netname{} on four tasks.
\end{abstract}
\section{Methods}
\begin{tabular}{lr}System & Accuracy\\\end{tabular}"""
        parts = extract(s)
        roles = list(tex_roles(parts))
        self.assertIn("title", roles)
        self.assertIn("abstract", roles)
        self.assertIn("caption", roles)
        self.assertIn("table", roles)
        names = macro_names([s])
        self.assertEqual(names[r"\netname"], "AirBench")
        self.assertEqual(macro_names([s, r"\newcommand{\netname}{AirSystem}"]), {})
        content = " ".join(readable(p[0], hints(p, names)) for p in parts if isinstance(p, tuple))
        self.assertIn("AirBench", content)
        self.assertEqual(tex_text(s), s)
        self.assertEqual(
            tex_text(r"\textbf{D}ense \textbf{R}etrieval \textbf{S}ystem"),
            r"\textbf{D}ense \textbf{R}etrieval \textbf{S}ystem",
        )

    def test_ambiguous_pair_gets_joint_review(self):
        from paper_context import parallel_usages
        from translation_checks import choose_review

        texts = {
            "a": "Neural networks can propagate sampling bias across cohorts.",
            "b": "Sampling bias measured on additional data.",
            "c": "We remove the bias term in the projection.",
        }
        roles = {"a": "prose", "b": "caption", "c": "prose"}
        t = TermIndex(texts, ())
        pairs = parallel_usages(texts, roles, t)
        self.assertIn((True, "sampling bias", ["a", "b"]), pairs)
        reasons = choose_review(
            texts, {"a": "抽样偏差", "b": "采样偏差", "c": "偏置项"}, texts, roles, [], set(), t, pairs
        )
        self.assertTrue(all(any("sampling bias" in s for s in reasons[k]) for k in ["a", "b"]))

    def test_ablation_codes_and_hyphenated_method(self):
        data = {"x": "LLM-as-a-judge compares GPU-based models. B: backbone, C: classifier."}
        t = TermIndex(data, ())
        masked, copies, _ = protect(data, t, [])
        self.assertEqual(list(copies["x"].values()), ["LLM-as-a-judge", "GPU", "B", "C"])
        self.assertEqual(unlock(masked["x"], copies["x"]), data["x"])
        with self.assertRaises(ValueError):
            validate_row("(a) First; (b) Second", "（a）前者", "tex")

    def test_layout_limits(self):
        s = r"\vbox to 4cm{\vfil\includegraphics[width=\linewidth]{abc.pdf}\vfil}"
        edited = fit_layout(s)
        self.assertIn(r"width=\linewidth,height=4cm,keepaspectratio", edited)
        self.assertEqual(fit_layout(edited), edited)
        self.assertEqual(fit_layout(r"\title{模型的\\语义对齐}"), r"\title{模型的语义对齐}")
        untouched = (
            r"\title{An English\\title}\vbox to 4cm{\vfil\includegraphics[height=2cm]{x.pdf}\vfil}"
        )
        self.assertEqual(fit_layout(untouched), untouched)


class ContextAndRecovery(unittest.TestCase):
    def test_move_an_index_with_its_concept(self):
        s = r"Write the state $x_t$ and speed $v_t$ at time $t$ as $a=b$ and $c=d$."
        piece = next(x for x in extract(s) if isinstance(x, tuple))
        translated = "在时刻 [[S2]]，状态 [[S0]] 和速度 [[S1]] 分别为 [[H3]] 和 [[H4]]。"
        self.assertEqual(
            restore(piece, translated), "在时刻 $t$，状态 $x_t$ 和速度 $v_t$ 分别为 $a=b$ 和 $c=d$。"
        )
        with self.assertRaises(ValueError):
            restore(piece, translated.replace("[[S2]]", "[[S0]]"))
        with self.assertRaises(ValueError):
            restore(piece, translated.replace("[[H3]] 和 [[H4]]", "[[H4]] 和 [[H3]]"))

    def test_citation_and_space_travel_together(self):
        s = r"Results for Method~\cite{a} are in \cref{tab:q}."
        piece = next(x for x in extract(s) if isinstance(x, tuple))
        self.assertEqual(
            restore(piece, "[[C1]] 列出了该方法[[C0]]的结果。"),
            r"\cref{tab:q} 列出了该方法~\cite{a}的结果。",
        )

    def test_dense_paragraph_retry(self):
        calls = []

        def run(args, input, **kwargs):
            data = json.loads(input.decode().splitlines()[-1])
            calls.append(data)
            if len(calls) == 1:
                reply = {"1": "测量 [[S0]] 和 [[S0]]。", "2": "摘要"}
            else:
                self.assertEqual(set(data["blocks"]), {"1"})
                self.assertIn("[[S1]]‹$v$›", data["annotated_reference"]["1"])
                reply = {"1": "测量状态 [[S0]] 和速度 [[S1]]。"}
            Path(args[-2]).write_text(json.dumps({"translations": reply}), encoding="utf8")
            return SimpleNamespace(returncode=0)

        with (
            tempfile.TemporaryDirectory() as d,
            patch("paper_translation.executable", return_value="fake"),
            patch("paper_translation.subprocess.run", side_effect=run),
        ):
            items = {"1": "Measure state [[S0]] and speed [[S1]].", "2": "Abstract"}
            for _ in range(2):
                zh = translate_blocks(
                    items, "tex", "test", d, meanings={"1": {"[[S0]]": "$x$", "[[S1]]": "$v$"}}
                )
                self.assertEqual(zh["1"], "测量状态 [[S0]] 和速度 [[S1]]。")
                self.assertEqual(zh["2"], "摘要")
            self.assertEqual(len(calls), 2)

    def test_model_identifier_guard(self):
        source = "We use AdaNet-17 and Zeta-V/16 with 24B parameters."
        piece = next(p for p in extract(source) if isinstance(p, tuple))
        self.assertEqual(hints(piece)["[[M0]]"], "AdaNet-17")
        self.assertIn("Zeta-V/16", piece[1])
        self.assertNotIn("亿", tex_text(source))
        with self.assertRaises(ValueError):
            validate_row("Use Model-A/32", "使用 Model-B/32", "pdf")

    def test_review_rejects_harmful_changes_individually(self):
        calls = []

        def run(args, input, **kwargs):
            data = json.loads(input.decode().splitlines()[-1])
            calls.append(data)
            if "opening" in data:
                reply = {"topic": "学术评测", "terms": {}}
            elif "draft" in data:
                reply = {"a": "方法明显优于基线。", "b": "保持不变。", "c": "推理更快，内存占用更少。"}
            else:
                reply = {
                    "a": "方法与基线相当。",
                    "b": "结果保持在 70%。",
                    "c": "推理时长更短且内存用量得到减少。",
                }
            Path(args[-2]).write_text(
                json.dumps(reply if "opening" in data else {"translations": reply}), encoding="utf8"
            )
            return SimpleNamespace(returncode=0)

        with (
            tempfile.TemporaryDirectory() as d,
            patch("paper_translation.executable", return_value="fake"),
            patch("paper_translation.subprocess.run", side_effect=run),
        ):
            items = {
                "a": "Performance is comparable to the baseline.",
                "b": "Results remain at 70%.",
                "c": "Inference is faster and memory usage decreases. " * 28,
            }
            out = translate_blocks(items, "pdf", "test", d)
            self.assertEqual(
                out, {"a": "方法与基线相当。", "b": "结果保持在 70%。", "c": "推理更快，内存占用更少。"}
            )
            report = json.loads((Path(d) / "quality.json").read_text("utf8"))
            self.assertEqual(set(report["review"]["kept_original"]), {"a", "b"})

    def test_names_not_glossary_instruction_text(self):
        texts = {"s": "The benchmark used a new platform. We present BrightForest, a language model."}
        data = paper_names(
            texts, ["Fabricated Name", "This", "The", "Method", r"\input{x}", "BrightForest"]
        )
        self.assertEqual(data, ["BrightForest"])

    def test_claim_strength(self):
        from translation_checks import stronger_claim

        self.assertTrue(stronger_claim("Excellent results compared to earlier work.", "优于以往方法"))
        self.assertFalse(stronger_claim("Our model outperforms the baseline.", "模型优于基线"))
        self.assertFalse(stronger_claim("The methods are competitive.", "这两种方法具有竞争力。"))


class PdfLayout(unittest.TestCase):
    def test_pdf_title_and_table(self):
        import pymupdf as pdf
        from pdf_segments import extract_pdf

        doc = pdf.open()
        page = doc.new_page(width=600, height=800)

        def put(x, y, text, size):
            page.insert_text((x, y), text, fontsize=size)

        put(164, 84, "A unified framework for evaluating learning", 15)
        put(222, 101, "in continuous settings", 15)
        put(120, 134, "Some Author, Other Author, Additional Author", 11)
        put(248, 170, "Abstract", 12)
        put(110, 196, "We compare three methods on a new public benchmark.", 10)
        for i, cell in enumerate(["Method", "83.7", "0.925", "0.5", "59"]):
            put(110 + i * 80, 260, cell, 10)
        put(110, 300, "References", 12)
        put(110, 324, "Unknown Author. A citation must remain in the source language.", 10)
        rows = dict(extract_pdf(doc))
        body = " ".join(x["en"] for x in rows.values())
        self.assertIn("learning in continuous", body)
        self.assertNotIn("Author", body)
        self.assertIn("public benchmark", body)
        self.assertNotIn("83.7", body)
        self.assertNotIn("Method", body)
        self.assertNotIn("citation", body)
        doc.close()


class TransferChecks(unittest.TestCase):
    def test_method_names_and_jargon_in_engine(self):
        calls = []

        def fake(args, input, **kwargs):
            payload = json.loads(input.decode().splitlines()[-1])
            calls.append(payload)
            # These rows deliberately do not reuse test papers or model names.
            self.assertIn("[[V0]]", payload["blocks"]["1"])
            self.assertNotIn("2", payload["blocks"])
            expected = ["RiverFlow", "prompt", "tokenizer", "token", "embedding", "logits"]
            self.assertEqual(list(payload["hints"]["1"].values()), expected)
            reply = {"1": "[[V0]] 用一个 [[V1]] 和一个 [[V2]]，从 [[V3]] 的 [[V4]] 计算 [[V5]]。"}
            Path(args[-2]).write_text(json.dumps({"translations": reply}), encoding="utf8")
            return SimpleNamespace(returncode=0)

        with (
            tempfile.TemporaryDirectory() as d,
            patch("paper_translation.executable", return_value="fake"),
            patch("paper_translation.subprocess.run", side_effect=fake),
        ):
            data = {
                "1": "RiverFlow uses a prompt and a tokenizer to map token embeddings to logits.",
                "2": "FlashAttention",
            }
            for mode in ("tex", "pdf"):
                result = translate_blocks(data, mode, "local", d)
                self.assertEqual(result["2"], "FlashAttention")
                self.assertEqual(
                    result["1"],
                    "RiverFlow 用一个 prompt 和一个 tokenizer，从 token 的 embedding 计算 logits。",
                )
            self.assertEqual(len(calls), 2)

    def test_user_phrases_precede_default_copy_policy(self):
        text = {"x": "We use image patches as input to a neural network."}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "terms.json"
            f.write_text(json.dumps({"image patches": "图像块"}), "utf8")
            idx = TermIndex(text, custom_terms(f))
            self.assertEqual(protect(text, idx, [])[1], {})
            self.assertIn("image patches", idx.guide(text, {"glossary": {}})["preferred"])

    def test_unrelated_patch_and_credential(self):
        text = {"x": "The language model uses an access token. We installed a security patch."}
        idx = TermIndex(text, ())
        self.assertEqual(protect(text, idx, [])[1], {})
        self.assertTrue(idx.ai)

    def test_user_terms_do_not_disable_non_ai_translation(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "terms.json"
            for value in ["not-json", "null", '{"example": 42}', '{"-" : "Other"}']:
                f.write_text(value, "utf8")
                with patch("builtins.print"):
                    self.assertEqual(custom_terms(f), ())

    def test_markers_are_preserved_or_rejected(self):
        from translation_checks import finish_spacing

        self.assertEqual(
            finish_spacing("[[N0]] 个样本，[[H1]]例如，第一组", {"[[N0]]": "310万", "[[H1]]": r"\eg"}),
            "[[N0]]个样本，[[H1]]，第一组",
        )
        self.assertEqual(finish_spacing("2.75亿 条数据", {}), "2.75亿条数据")
        for mode in ("tex", "pdf"):
            for t in ["丢失", "[[V0]][[V0]]", "[[V0]][[V1]][[V2]]"]:
                with self.assertRaises(ValueError):
                    validate_row("[[V0]] and [[V1]]", t, mode)

    def test_distributed_terms_and_negation(self):
        from translation_checks import risks

        self.assertTrue(
            risks("The exposure was not predictive.", "暴露情况具有预测作用。", "prose", [], False)
        )
        self.assertTrue(risks("The adaptation could help.", "适配有帮助。", "prose", [], False))
        self.assertFalse(risks("They cannot rule it out.", "他们无法排除这一点。", "prose", [], False))

    def test_localized_text_is_inert_in_source_code(self):
        cases = [
            r"\verb+9 million+",
            r"\href{https://example.test/200}{Platform}",
            r"\texttt{1.2 million}",
            r"\label{x:04}",
            r"\input{season-2024}",
            r"\author{John Token}",
            r"\cite{smith2021}",
            r"\(12.5\text{ million}\)",
            r"\begin{lstlisting}sum = 4 million\end{lstlisting}",
        ]
        for c in cases:
            self.assertEqual(tex_text(c), c)


if __name__ == "__main__":
    unittest.main()
