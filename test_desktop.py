"""Desktop presentation logic, without a GUI session or translation calls."""

import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).parent / "src"))
from desktop_ui import cached_titles, describe, row_group
from paperqueue import Paper


class QueueLabels(TestCase):
    def test_summarize_traceback_without_changing_record(self):
        failure = r"subprocess.CalledProcessError: Command C:\Users\Example failed"
        task = Paper("2501.00001", "arXiv", state="失败", detail=failure, log="worker.log")
        self.assertEqual(row_group(task), "待处理")
        self.assertEqual(describe(task), ("失败", "翻译中断，查看日志"))
        self.assertEqual(task.record()["detail"], failure)

    def test_archive_does_not_masquerade_as_a_translation_failure(self):
        task = Paper("2602.00001", "arXiv", state="已完成", detail="归档失败 · Zotero 不可用")
        self.assertEqual(row_group(task), "待处理")
        self.assertEqual(describe(task)[0], "待归档")
        task.archiving = True
        self.assertEqual(row_group(task), "进行中")
        self.assertEqual(describe(task)[0], "归档中")
        task.archiving = False
        task.detail = "原文和译文已就绪 · EXAMPLE"
        self.assertEqual(row_group(task), "已完成")
        self.assertEqual(describe(task)[1], "已归档到 Zotero")

    def test_titles_by_filename_survive_missing_or_damaged_cache(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            self.assertEqual(cached_titles(home), {})
            cache = home / "data/library-titles.json"
            cache.parent.mkdir()
            cache.write_text("invalid", "utf8")
            self.assertEqual(cached_titles(home), {})
            cache.write_text(
                json.dumps({"arXiv/2501.00001/2501.00001-luna-zh.pdf:20:99": "Paper"}), "utf8"
            )
            self.assertEqual(cached_titles(home), {"2501.00001-luna-zh.pdf": "Paper"})
