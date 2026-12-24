"""Offline regression checks. No Codex quota or Zotero library is used."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent/'src'))
from tex_segments import extract, restore
from paper_translation import translate_blocks, unpack


class Pipeline(TestCase):
    def test_layout_primitives_are_not_translation_blocks(self):
        text=r"""\vbox to 5cm{\vfil\includegraphics[width=\linewidth]{a.png}\vfil}
\hbox spread 1em{Translate only this label}
\vtop to \textheight{\vfil}
\caption{Second caption}"""
        pieces=extract(text)
        self.assertEqual([part[0] for part in pieces if isinstance(part,tuple)],
                         ['Translate only this label','Second caption'])
        self.assertEqual(text,''.join(v if isinstance(v,str) else restore(v,v[0]) for v in pieces))

    def test_recover_only_invalid_rows(self):
        calls=[]
        def run(args,input,**kwargs):
            payload=json.loads(input.decode().splitlines()[-1])
            calls.append(payload)
            if len(calls)==1:
                reply={'1':'摘要','2':'超过 [[H0]][[H1]] 百万个组件'}
            else:
                self.assertEqual(list(payload['blocks'].values()),['Over','million','components'])
                reply=dict(zip(payload['blocks'],['超过','百万','个组件']))
            Path(args[-2]).write_text(json.dumps({'translations':reply}),encoding='utf8')
            return SimpleNamespace(returncode=0)
        with TemporaryDirectory() as d, patch('paper_translation.executable',return_value='fake'), patch('paper_translation.subprocess.run',side_effect=run):
            blocks={'1':'Abstract','2':'Over [[H0]][[H1]] million[[H2]] components'}
            for _ in range(2):
                translated=translate_blocks(blocks,'tex','test',d)
                self.assertEqual(translated['1'],'摘要')
                final=restore((blocks['2'],[r'\textbf{','24.6','}']),translated['2'])
                self.assertEqual(final,r'超过 \textbf{24.6 百万} 个组件')
            self.assertEqual(len(calls),2)

    def test_roundtrip(self):
        s=r"""\documentclass{article}
\newcommand{\name}{Untranslated Model}
\title{Document title}
\author{Jane Doe}
\begin{document}
% Private comment
We use $x=2$ and \cite{smith} to measure 12\% of this area.
\begin{equation}x^2=4\end{equation}
\begin{adjustbox}{width=0.48\textwidth}
\includegraphics[width=\linewidth]{figures/image.png}
\end{adjustbox}
\begin{verbatim}
this code is opaque
\end{verbatim}
\begin{thebibliography}{9}
\bibitem{smith} A real reference.
\end{thebibliography}
\end{document}"""
        parts=extract(s)
        payload=' '.join(piece[0] for piece in parts if isinstance(piece,tuple))
        self.assertIn('Document title',payload)
        for hidden in ['smith','Jane Doe','Private comment','width=', 'Untranslated Model',
                       '12','x=2','image.png','this code','real reference']:
            self.assertNotIn(hidden,payload)
        self.assertEqual(s,''.join(v if isinstance(v,str) else restore(v,v[0]) for v in parts))

    def test_inline_layout_stays_with_sentence(self):
        from tex_segments import hints
        s=r"""\title{Study of water\\in dry regions}
We introduce \textbf{AQUA}, a collection of 3,800 observations."""
        blocks=[x for x in extract(s) if isinstance(x,tuple)]
        self.assertEqual(len(blocks),2)
        self.assertEqual(hints(blocks[0])['[[H0]]'],'line break')
        self.assertIn('3,800',hints(blocks[1]).values())
        self.assertIn('AQUA',blocks[1][0])

    def test_paper_brief_precedes_translation_and_review_is_checked(self):
        calls=[]
        def run(args,input,**kwargs):
            payload=json.loads(input.decode().splitlines()[-1])
            calls.append(payload)
            if 'opening' in payload:
                data={'topic':'降水观测','terms':{'rain gauge':'雨量计','unused':'无关'}}
            elif 'draft' in payload:
                data={'translations':{'1':'错误 [[H2]]'}}
            else:
                data={'translations':{'1':'雨量计 [[H0]]'}}
            Path(args[-2]).write_text(json.dumps(data),encoding='utf8')
            return SimpleNamespace(returncode=0)
        with TemporaryDirectory() as d, patch('paper_translation.executable',return_value='fake'), patch('paper_translation.subprocess.run',side_effect=run):
            blocks={'1':'rain gauge '*120+'[[H0]]'}
            self.assertEqual(translate_blocks(blocks,'tex','test',d)['1'],'雨量计 [[H0]]')
            self.assertEqual(calls[1]['glossary'],{'rain gauge':'雨量计'})
            self.assertEqual(len(calls),3)

    def test_citation_may_move_but_math_must_remain_ordered(self):
        piece=(r'Low [[H0]] vs [[H1]] in [[C2]]',[r'$x$',r'$y$',r'\cite{wu}'])
        self.assertEqual(restore(piece,'[[C2]] 中 [[H0]] 小于 [[H1]]'),r'\cite{wu} 中 $x$ 小于 $y$')
        for bad in ['[[C2]][[H1]][[H0]]','[[H0]][[H1]]',r'\input{file}[[H0]][[H1]][[C2]]']:
            with self.assertRaises(ValueError):restore(piece,bad)

    def test_glossary_is_grounded(self):
        data={'translations':{'1':'雨量计'},'terms':{'rain gauge':'雨量计','unrelated':'雨量计','rain':'错误'}}
        self.assertEqual(unpack(json.dumps(data),{'1':'rain gauge'},'pdf')[1],{'rain gauge':'雨量计'})

    def test_retry_context_and_resumption(self):
        calls=[]
        def run(args,input,**kwargs):
            payload=json.loads(input.decode().splitlines()[-1])
            calls.append(payload)
            data={'translations':{k:'雨量计' for k in payload['blocks']},'terms':{'rain gauge':'雨量计'}}
            Path(args[-2]).write_text('{}' if len(calls)==1 else json.dumps(data),encoding='utf8')
            return SimpleNamespace(returncode=0)
        with TemporaryDirectory() as d, patch('paper_translation.executable',return_value='fake'), patch('paper_translation.subprocess.run',side_effect=run):
            blocks={str(i):'rain gauge' for i in range(61)}
            for _ in range(2):
                self.assertEqual(len(translate_blocks(blocks,'tex','test',d)),61)
            self.assertEqual(len(calls),3)
            self.assertEqual(calls[-1]['glossary'],{'rain gauge':'雨量计'})
            self.assertEqual(calls[-1]['previous']['translation'],'雨量计')


if __name__=='__main__':main()
