"""Locate the document root without modifying downloaded sources."""
from pathlib import Path
import re
def uncomment(s):
    return re.sub(r'(?<!\\)%[^\n]*','',s)
def entry(paper):
    candidates=[]
    for p in paper.rglob('*.tex'):
        if not p.is_file():continue
        text=uncomment(p.read_text('utf8',errors='replace'))
        if re.search(r'\\documentclass\b',text) and re.search(r'\\begin\s*\{document\}',text):
            candidates.append(p)
    if not candidates:
        if (paper/'main.tex').is_file():return paper/'main.tex'
        raise ValueError('源码中没有找到 LaTeX 主文件。可下载原文 PDF 后选择「选 PDF」。')
    depth=min(len(p.relative_to(paper).parts) for p in candidates)
    top=[p for p in candidates if len(p.relative_to(paper).parts)==depth]
    if len(top)==1:return top[0]
    main=[p for p in top if p.name.lower()=='main.tex']
    if len(main)==1:return main[0]
    raise ValueError('存在多个可能的主文件：'+'、'.join(str(p.relative_to(paper)) for p in top[:5])+'。可改用本地 PDF。')
def sources(root,main):
    # Skip old drafts only when every included file can be resolved literally.
    others=sorted(p for p in root.rglob('*.tex') if p!=main)
    todo=[main];visited=set()
    while todo:
        p=todo.pop()
        if p in visited:continue
        visited.add(p)
        text=uncomment(p.read_text('utf8',errors='replace'))
        if re.search(r'\\(?:subfile|import|subimport|inputfrom|includeonly)\b|\\(?:input|include)\b(?!\s*\{)',text):return others+[main]
        for name in re.findall(r'\\(?:input|include)\s*\{([^}]*)\}',text):
            child=Path(name.strip())
            if not child.suffix:child=child.with_suffix('.tex')
            if child.is_absolute() or '..' in child.parts or not (root/child).is_file():return others+[main]
            if child.suffix=='.tex':todo.append(root/child)
    if len(visited)==1:return others+[main]
    return [p for p in others if p in visited]+[main]
def legacy_minted(dest):
    if not ((dest/'default.pygstyle').exists() and (dest/'listing1.pygtex').exists()):return
    for p in dest.rglob('*.tex'):
        t=p.read_text('utf8')
        fixed=re.sub(r'(\\usepackage\s*\[[^\]]*\bfrozencache\b[^\]]*\]\s*)\{minted\}',r'\1{minted2}',t)
        if fixed!=t:
            from jobfiles import write
            write(p,fixed)
