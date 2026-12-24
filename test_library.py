"""Exercise the library with a disposable set of output paths."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / 'src'))
import translation_library as lib


class LibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        paths = patch.multiple(lib, DATA=root/'data', LIBRARY=root/'books')
        paths.start()
        self.addCleanup(paths.stop)
        self.old = lib.DATA/'outputs'
        self.old.mkdir(parents=True)

    def test_versions_and_local_pdf(self):
        a = lib.destination('2512.15603v1-luna-zh.pdf')
        b = lib.destination('2512.15603v2-gpt-6-sol-zh.pdf')
        self.assertEqual(a.parent, b.parent)
        self.assertEqual(a.parent.name, '2512.15603')
        self.assertEqual(lib.destination('report-zh.pdf',False).parent.name,'本地 PDF')
        with self.assertRaises(ValueError):
            lib.destination('../other.pdf')

    def test_migration_and_search_links(self):
        old = self.old/'2512.15603v1-luna-zh.pdf'
        old.write_bytes(b'old')
        with patch.object(lib,'title',return_value='A < B'):
            lib.rebuild()
            index = lib.rebuild().read_text('utf8')
        new = Path(lib.resolve_old(str(old)))
        self.assertEqual(new.read_bytes(),b'old')
        self.assertEqual(index.count('<tr><td>'),1)
        self.assertIn('A &lt; B',index)
        self.assertIn('arXiv/2512.15603/'+old.name,index)

    def test_migration_conflict(self):
        old = self.old/'2512.15603v1-luna-zh.pdf'
        old.write_bytes(b'old')
        new = lib.destination(old.name)
        new.write_bytes(b'new')
        lib.migrate()
        lib.migrate()
        self.assertEqual(new.read_bytes(),b'new')
        self.assertEqual({p.read_bytes() for p in new.parent.glob('*.pdf')},{b'old',b'new'})

    def test_editions_share_a_group_and_keep_searchable_versions(self):
        for file in ("2601.01234v1-luna-zh.pdf", "2601.01234v2-luna-v1.8.0-zh.pdf"):
            lib.destination(file).write_bytes(b"fixture")
        lib.destination("local & notes.pdf", False).write_bytes(b"fixture")
        with patch.object(lib, "title", return_value='Text <test> & quotes "'):
            page = lib.rebuild().read_text("utf8")
        self.assertEqual(page.count('data-base="2601.01234"'), 2)
        self.assertEqual(page.count('data-model="gpt-6-luna"'), 2)
        self.assertIn("gpt-6-luna · v1.8.0", page)
        self.assertIn('data-base=""', page)
        self.assertIn('local%20%26%20notes.pdf', page)
        self.assertIn("Text &lt;test&gt; &amp; quotes &quot;", page)
        self.assertNotIn("<!--logo-->", page)


if __name__ == '__main__':
    unittest.main()
