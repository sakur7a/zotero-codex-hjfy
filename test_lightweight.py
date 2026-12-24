"""Cold runs, partial recovery, usage accounting, and non-resident model discovery."""

import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from codex_runtime import EDITOR, cached_models, translation_options, standalone, use_editor
from verbatim import paper_names
from paper_translation import groups, translate_blocks
from translation_usage import events, built
from ai_terminology import TermIndex
from term_review import variants, approved_edits, join_footnotes


class ConsistencyTests(TestCase):
    def test_decisions_are_block_scoped_and_source_grounded(self):
        source = {
            "1": "River erosion",
            "2": "We observe river erosion.",
            "3": "River erosion occurs here.",
            "4": "River erosion at night.",
            "5": "A different process occurs.",
        }
        roles = {"1": "title"}
        target = {
            "1": "河流侵蚀",
            "2": "我们观察到河流侵蚀。",
            "3": "此处存在河道侵蚀。",
            "4": "夜间河道侵蚀。",
            "5": "河道侵蚀带来新变化。",
        }
        glossary = {"river erosion": "河流侵蚀"}
        index = TermIndex(source, ())
        proposals = variants(source, target, source, roles, glossary, index)
        self.assertEqual(set(proposals["river erosion"]["samples"]), set("1234"))
        choices = {"river erosion": {"use": "河流侵蚀", "ids": ["3", "5", "other"]}}
        edits = approved_edits(choices, proposals, source, target, source, "tex", {})
        self.assertEqual(set(edits), {"3"})
        choices["river erosion"]["use"] = "未经核对的新译法"
        self.assertFalse(approved_edits(choices, proposals, source, target, source, "tex", {}))
        index.by_key["3"] = {"river erosion": SimpleNamespace(category="用户", note="", zh="河道侵蚀")}
        self.assertFalse(variants(source, target, source, roles, glossary, index))

    def test_only_a_duplicated_source_boundary_is_joined(self):
        original = {"a": "We use the samples", "note": "Source:", "b": ". The results follow."}
        out = {"a": "我们使用这些样本。", "note": "来源", "b": "。结果如下。"}
        join_footnotes(original, out, {})
        self.assertTrue(out["a"].endswith("。"))
        join_footnotes(original, out, {"note": "footnote"})
        self.assertEqual(out, {"a": "我们使用这些样本", "note": "来源", "b": "。结果如下。"})
        out["a"] += "！"
        join_footnotes(original, out, {"note": "footnote"})
        self.assertTrue(out["a"].endswith("！"))


def completed(**overrides):
    counters = dict(
        input_tokens=1000, cached_input_tokens=600, output_tokens=50, reasoning_output_tokens=8
    )
    counters.update(overrides)
    return json.dumps(dict(type="turn.completed", usage=counters)).encode()


class UsageTests(TestCase):
    def test_multi_turn_subsets_not_double_counted(self):
        data = events(b"\n".join([b"warning", b'{"type":"item.completed"}', completed(), completed()]))
        self.assertEqual(data["total_tokens"], 2100)
        self.assertEqual(data["uncached_plus_output"], 900)
        self.assertEqual(data["reasoning_output_tokens"], 16)

    def test_partial_or_absent_usage_is_unknown(self):
        for raw in [
            b"",
            b"[]",
            b'{"type":"turn.failed"}',
            completed(output_tokens=None),
            completed() + b'\n{"type":"turn.completed"}',
        ]:
            self.assertIsNone(events(raw)["total_tokens"])
        for raw in [completed(cached_input_tokens=None), completed(cached_input_tokens=1200)]:
            self.assertEqual(events(raw)["total_tokens"], 1050)
            self.assertIsNone(events(raw)["uncached_plus_output"])

    def test_cli_features_are_discovered_not_assumed(self):
        text = b"--effort --disable --no-subagents --web-search disabled --no-read-memories"
        with patch(
            "codex_runtime.sp.check_output",
            side_effect=[text, b"plugins stable true\napps stable true"],
        ):
            args = translation_options(__file__)
        for flag in [
            "--ephemeral",
            "read-only",
            "low",
            "plugins",
            "apps",
            "--no-read-memories",
            "--no-subagents",
            "--web-search",
        ]:
            self.assertIn(flag, args)
        self.assertNotIn("shell_tool", args)
        self.assertNotIn("--ignore-user-config", args)
        self.assertNotIn("--ignore-rules", args)
        with patch("codex_runtime.sp.check_output", return_value=b"--json"):
            self.assertNotIn("--disable", translation_options(__file__))

    def test_local_model_cache_age_and_filtering(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, CODEX_HOME=d):
            path = Path(d) / "models_cache.json"
            path.write_text(
                json.dumps(
                    dict(
                        models=[
                            dict(
                                slug="kept",
                                visibility="list",
                                supported_reasoning_levels=[dict(effort="low")],
                            ),
                            dict(slug="hidden", visibility="hide"),
                            dict(slug="bad arg", visibility="list"),
                            dict(
                                slug="expensive",
                                visibility="list",
                                supported_reasoning_levels=[dict(effort="high")],
                            ),
                        ]
                    )
                ),
                "utf8",
            )
            self.assertEqual(cached_models(), ["kept"])
            os.utime(path, (time.time() - 8000,) * 2)
            self.assertEqual(cached_models(), [])
            self.assertEqual(cached_models(None), ["kept"])

    def test_standalone_and_existing_instructions(self):
        with patch("codex_runtime.sp.check_output", return_value=b"--no-daemon"):
            self.assertEqual(standalone(__file__), [__file__, "--no-daemon"])
        with TemporaryDirectory() as d, patch.dict(
            os.environ, CODEX_HOME=d, HJFY_NATIVE_INSTRUCTIONS="0"
        ):
            self.assertTrue(use_editor())
            (Path(d) / "config.toml").write_text('model_instructions_file = "my.md"', "utf8")
            self.assertFalse(use_editor())

    def test_cased_table_label_needs_independent_name_evidence(self):
        texts = {
            "a": "Swallow",
            "b": "Width",
            "c": "A swallow flew away. The Swallow dataset measures speed.",
        }
        self.assertEqual(paper_names(texts, [], {"a": "table", "b": "table"}), ["Swallow"])

    def test_marker_budget_and_block_limit(self):
        data = {str(k): "[[S0]]" * 50 for k in range(3)}
        self.assertEqual([len(b) for b in groups(data)], [2, 1])
        self.assertEqual([len(b) for b in groups({str(i): "a" for i in range(62)})], [60, 2])


class CheckpointTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.progress = self.folder / "mirror.json"
        self.calls = []
        self.replies = []
        self.enterContext(patch.dict(os.environ, HJFY_USAGE_PATH=str(self.progress), HJFY_FRESH="0"))
        self.enterContext(patch("paper_translation.executable", return_value="fake"))
        self.enterContext(patch("paper_translation.subprocess.run", side_effect=self.cli))

    def cli(self, args, input, **kwargs):
        self.assertIn("--json", args)
        self.assertIn("--ephemeral", args)
        files = os.listdir(kwargs["cwd"])
        self.assertTrue(not files or files == ["editor.md"])
        if files:
            self.assertEqual((Path(kwargs["cwd"]) / "editor.md").read_text("utf8"), EDITOR)
        self.assertTrue(Path(args[-2]).is_absolute())
        data = json.loads(input.decode().splitlines()[-1])
        self.calls.append(data)
        reply = self.replies.pop(0)
        if reply is False:
            return SimpleNamespace(returncode=1, stdout=b'{"type":"turn.failed"}')
        Path(args[-2]).write_text(
            json.dumps(reply if "opening" in data else {"translations": reply}), "utf8"
        )
        return SimpleNamespace(returncode=0, stdout=completed())

    def usage(self):
        self.assertEqual(self.progress.read_bytes(), (self.folder / "usage.json").read_bytes())
        return json.loads(self.progress.read_text("utf8"))

    def test_keep_good_rows_after_failed_repair_and_restart(self):
        batch = {"a": "Abstract", "b": "Measure [[S0]] and [[S1]]."}
        self.replies = [{"a": "摘要", "b": "测量 [[S0]]。"}, False]
        with self.assertRaises(RuntimeError):
            translate_blocks(batch, "tex", "test", self.folder)
        self.assertEqual(list(self.calls[1]["blocks"]), ["b"])
        self.assertEqual(self.usage()["status"], "failed")
        self.assertEqual(self.usage()["retries"], 1)
        self.assertEqual(self.usage()["unreported"], 1)
        self.assertIsNone(self.usage()["usage"]["total_tokens"])
        self.replies = [{"b": "测量 [[S0]] 和 [[S1]]。"}]
        value = translate_blocks(batch, "tex", "test", self.folder)
        self.assertEqual(value["a"], "摘要")
        self.assertEqual(list(self.calls[2]["blocks"]), ["b"])
        self.assertEqual(self.usage()["row_hits"], 1)
        self.assertEqual(self.usage()["usage"]["uncached_plus_output"], 450)
        self.assertNotIn("Measure", self.progress.read_text("utf8"))

    def test_multiple_repair_passes_narrow_the_failed_set(self):
        batch = {k: "Observe [[S0]] and [[S1]]." for k in "abc"}
        good = "观测 [[S0]] 和 [[S1]]。"
        self.replies = [{"a": good}, {"b": good, "c": "观测。"}, {"c": good}]
        self.assertEqual(
            translate_blocks(batch, "tex", "test", self.folder), dict.fromkeys("abc", good)
        )
        self.assertEqual([list(d["blocks"]) for d in self.calls], [list("abc"), list("bc"), ["c"]])
        self.assertEqual(self.usage()["retries"], 2)
        self.assertEqual(self.usage()["usage"]["total_tokens"], 3150)
        translate_blocks(batch, "tex", "test", self.folder)
        self.assertEqual(self.usage()["row_hits"], 3)
        self.assertEqual(self.usage()["usage"]["total_tokens"], 0)

    def test_recheck_each_cached_row_and_reset_on_model_or_hints_change(self):
        batch = {"a": "Abstract", "b": "Variable [[S0]]"}
        args = (batch, "tex", "test", self.folder)
        good = {"a": "摘要", "b": "变量 [[S0]]"}
        self.replies = [good, {"b": good["b"]}, good, good]
        translate_blocks(*args)
        path = self.folder / "paragraphs.json"
        data = json.loads(path.read_text("utf8"))
        data["rows"]["b"]["text"] = "变量"
        path.write_text(json.dumps(data), "utf8")
        translate_blocks(*args)
        self.assertEqual(list(self.calls[-1]["blocks"]), ["b"])
        translate_blocks(*args, meanings={"b": {"[[S0]]": "$x$"}})
        self.assertIn("b", self.calls[-1]["blocks"])
        translate_blocks(batch, "tex", "different-model", self.folder)
        self.assertEqual(self.usage()["row_hits"], 0)
        self.assertEqual(len(self.calls), 4)

    def test_fresh_bypasses_brief_paragraphs_and_review(self):
        args = ({"a": "A rain gauge measures rainfall. " * 42}, "tex", "test", self.folder)
        first = [{"topic": "降水观测"}, {"a": "雨量计测量降雨量。"}, {"a": None}]
        self.replies = first * 2
        started = time.monotonic()
        value = translate_blocks(*args)
        built(self.folder, started)
        self.assertEqual(self.usage()["status"], "complete")
        self.assertIn("wall_seconds", self.usage())
        self.assertEqual(translate_blocks(*args), value)
        self.assertEqual(self.usage()["calls"], 0)
        self.assertEqual(self.usage()["cache_hits"], 2)
        with patch.dict(os.environ, HJFY_FRESH="1"):
            self.assertEqual(translate_blocks(*args), value)
        self.assertEqual(self.usage()["calls"], 3)
        self.assertTrue(self.usage()["fresh"])
        self.assertEqual(self.usage()["cache_hits"] + self.usage()["row_hits"], 0)
        self.assertEqual(self.usage()["usage"]["total_tokens"], 3150)
