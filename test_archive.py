import sys
from unittest import TestCase, main
from unittest.mock import Mock
sys.path.insert(0, "src")
from paperqueue import canonical
from zotero_local import Zotero

class ArchiveTests(TestCase):
    def test_arxiv(self):
        for text in ('2610.18933v2', 'https://arxiv.org/abs/2610.18933v2',
                     'https://arxiv.org/pdf/2610.18933v2.pdf'):
            self.assertEqual(canonical(text), ('2610.18933v2', 'arXiv'))

    def test_match(self):
        client = Zotero.__new__(Zotero)
        item = {'url': 'https://arxiv.org/abs/2610.18933'}
        client.search = Mock(return_value=[item, {'extra': '2610.189331'}])
        self.assertEqual(client.match('2610.18933v2'), [item])
        self.assertEqual(client.match('2401.12345'), [])

if __name__ == '__main__':
    main()
