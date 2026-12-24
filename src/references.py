"""Keep reference data out of language-model output and restore older cached files."""
import re,unicodedata
ENV=re.compile(r'\\begin\s*\{thebibliography\}.*?\\end\s*\{thebibliography\}',re.S)
TEXHEAD=re.compile(r'\\(?:section|chapter)\*?\s*(?:\[[^\]]*\])?\s*\{\s*(?:references(?:\s+and\s+notes)?|bibliography|works cited|literature cited|参考文献|参考资料|引用文献|文献目录)\s*\}',re.I)
STOP=re.compile(r'\\(?:end\s*\{document\}|appendix\b|(?:section|chapter)\*?\s*[\[{]|begin\s*\{appendices\})')
ITEM=re.compile(r'\\bibitem\b')
MARK=re.compile(r'% *LUNA_KEEP_REFS_(\d+)_END')
CITE=re.compile(r'(\\(?:[Cc]ite[A-Za-z]*|nocite|parencite|textcite|autocite|bibliography|bibliographystyle|addbibresource)\*?)((?:\s*\[[^][]*\])*\s*)\{([^{}]*)\}')
def uncomment(s):
    return re.sub(r'(?<!\\)%[^\n]*',lambda m:' '*len(m[0]),s)
def regions(s):
    plain=uncomment(s)
    plain=re.sub(r'\\begin\{(verbatim\*?|Verbatim|lstlisting|minted|comment)\}.*?\\end\{\1\}',lambda m:' '*len(m[0]),plain,flags=re.S)
    spans=[m.span() for m in ENV.finditer(plain)]
    for m in TEXHEAD.finditer(plain):
        end=STOP.search(plain,m.end());b=end.start() if end else len(s)
        body=plain[m.end():b]
        if not body.strip() or r'\begin{thebibliography}' in body:continue
        if not ITEM.search(body) and re.search(r'\\(?:input|include|bibliography|printbibliography)\b',body):continue
        if body.strip():spans.append((m.end(),b))
    for m in ITEM.finditer(plain):
        if any(a<=m.start()<b for a,b in spans):continue
        end=STOP.search(plain,m.end())
        spans.append((m.start(),end.start() if end else len(s)))
    return sorted(spans)
def mask(s):
    spans=regions(s)
    for index,(a,b) in reversed(list(enumerate(spans))):
        s=s[:a]+'\n% LUNA_KEEP_REFS_'+str(index)+'_END\n'+s[b:]
    return s
def only_refs(s):
    return bool(regions(s)) and not uncomment(mask(s)).strip()
def restore_refs(original,text):
    spans=regions(original)
    if not spans:return text
    if only_refs(original):return original
    markers=list(MARK.finditer(text))
    if markers:
        if [m[1] for m in markers]!=list(map(str,range(len(spans)))):raise ValueError('文献保护标记缺失或顺序异常')
        target=[m.span() for m in markers]
    else:target=regions(text)
    if len(target)!=len(spans):raise ValueError('译文与原文的参考文献区域数量不一致')
    for (a,b),(x,y) in reversed(list(zip(spans,target))):
        text=text[:x]+original[a:b]+text[y:]
    return text
def protect(original,text):
    text=restore_refs(original,text)
    # Only replace keys when the command sequence is unambiguous.
    def active(s):
        src=uncomment(s)
        return [m for m in CITE.finditer(s) if src[m.start()]=='\\' and re.fullmatch(r'[\w:.,/+* -]+',m[3])]
    a,b=active(original),active(text)
    if [(m[1],m[3]) for m in a]==[(m[1],m[3]) for m in b]:return text
    from collections import Counter
    if Counter((m[1],m[3]) for m in a)==Counter((m[1],m[3]) for m in b):return text
    if [m[1] for m in a]!=[m[1] for m in b]:
        raise ValueError('引用命令或引用键有缺漏')
    for x,y in reversed(list(zip(a,b))):
        if x[3]!=y[3]:
            if x[3] in [m[3] for m in b] and y[3] in [m[3] for m in a]:raise ValueError('引用键对应关系不明确')
            text=text[:y.start(3)]+x[3]+text[y.end(3):]
    return text
def heading(line):
    s=re.sub(r'\s+','',unicodedata.normalize('NFKC',line).lower()).strip(':：.')
    if re.match(r'^(?:references|bibliography)\s*[:.]?\s*\[1\]',s):return 'refs'
    if re.fullmatch(r'(?:\d+(?:\.\d+)*[.)]?|[ivxl]+[.)]?)?(?:references(?:andnotes)?|bibliography|workscited|literaturecited|参考文献|引用文献|参考资料)',s):return 'refs'
    if re.fullmatch(r'(?:appendix|appendices|supplementary(?:material|information)|附录|补充材料)[a-z0-9:：.]*',s):return 'resume'
    if re.match(r'^(?:appendix|附录)\s+[A-Za-z0-9]+[.:：\s]',line.strip(),re.I) and len(line)<100:return 'resume'
    return ''
def pdf_region(lines,inside):
    before=inside
    for row in lines:
        kind=heading(''.join(x['text'] for x in row['spans']))
        if kind=='refs':return True,True
        if kind=='resume':return before,False
    return inside,inside
