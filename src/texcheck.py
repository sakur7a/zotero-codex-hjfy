"""Validate cross-reference keys against the corresponding source, including cached translations."""
from collections import Counter
from jobfiles import write
from compat import labels_only
from references import protect,only_refs
import re
REF=re.compile(r'\\(?:[cC]ref|ref|eqref|pageref|autoref|label)\*?\{[A-Za-z0-9_:./,+ -]+\}')
def repair(original,text):
    expected=Counter(REF.findall(original))
    missing=expected-Counter(REF.findall(text))
    for ref,count in missing.items():
        prefix=ref[:-1]
        pat=re.compile(re.escape(prefix)+r'(?=[），。：；！？、])')
        if len(pat.findall(text))==count:
            text=pat.sub(lambda _:ref,text)
    # Restore a dropped closing delimiter only for exact numeric literals in the source.
    def percent(m):
        value=m.group()+'$'
        return value if value in original and text.count(value)<original.count(value) else m.group()
    text=re.sub(r'\$\d+(?:\.\d+)?\\%(?=[，。；、：）])',percent,text)
    # Only collapse a complete, adjacent duplicate that occurs once in the source.
    lines=text.splitlines(keepends=True)
    defs=Counter(l.strip() for l in original.splitlines() if l.lstrip().startswith(r'\newcommand'))
    seen=[]
    for line in lines:
        d=line.strip()
        if seen and defs[d]==1 and d==seen[-1].strip() and d.endswith('}') and d.count('{')==d.count('}') and re.match(r'^\\newcommand\*?\{\\[A-Za-z@]+\}',d):
            continue
        seen.append(line)
    return ''.join(seen)
def verify(paper,dest,files):
    for src in files:
        rel=src.relative_to(paper)
        file=dest/rel
        original=src.read_text('utf8')
        if not file.is_file():raise SystemExit('DETAIL 缺少译稿文件：'+str(rel))
        text=file.read_text('utf8')
        if labels_only(original) or only_refs(original):
            if text!=original:
                write(file,original)
                print('FIX 恢复原文数据 '+str(rel),flush=True)
            continue
        try:fixed=protect(original,repair(original,text))
        except ValueError as e:raise SystemExit('DETAIL '+str(rel)+'：'+str(e))
        for c in ('\u200b','\ufeff','\u2060'):
            if c not in original:fixed=fixed.replace(c,'')
        if fixed!=text:
            write(file,fixed)
            print('FIX',rel,flush=True)
        strip=lambda t:re.sub(r'(?<!\\)%[^\n]*','',t)
        missing=Counter(REF.findall(strip(original)))-Counter(REF.findall(strip(fixed)))
        if missing:
            print('DETAIL 引用校验未通过：'+str(rel)+' 缺少 '+next(iter(missing)),flush=True)
            raise ValueError(str(rel))
