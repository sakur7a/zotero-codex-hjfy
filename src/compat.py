"""Local, conservative transformations on a disposable typesetting copy."""
from pathlib import Path
import re
from jobfiles import write

CJK=re.compile('[\u3000-\u303f\u3400-\u9fff\uff00-\uffef\u2018-\u201f]')
ESC=dict(zip('\\{}$&#_%^~',[r'\textbackslash{}',r'\{',r'\}',r'\$',r'\&',r'\#',r'\_',r'\%',r'\textasciicircum{}',r'\textasciitilde{}']))
DEF=re.compile(r'(?m)^[ \t]*\\newtcblisting\s*\{([A-Za-z@]+)\}\s*(?:\[(\d)\]\s*)?\{')
LITERAL=re.compile(r'(?ms)^[ \t]*\\begin\{(verbatim\*?|Verbatim|minted|lstlisting|comment|tcblisting)\}.*?^[ \t]*\\end\{\1\}')
def endgroup(s,i):
    depth=0
    while i<len(s):
        if s[i]=='\\':
            i+=2;continue
        if s[i]=='%':
            i=s.find('\n',i)
            if i<0:return None
        elif s[i]=='{':depth+=1
        elif s[i]=='}':
            depth-=1
            if not depth:return i+1
        i+=1
    return None

def labels_only(text):
    rows=[l for l in text.splitlines() if l.strip() and not l.lstrip().startswith('%')]
    return bool(rows) and all(re.fullmatch(r'\s*\\newlabel\{[^{}]+\}\{.*\}\s*(?:%.*)?',l) for l in rows)

def literal_body(body):
    result=[]
    for row in body.splitlines():
        row=row.expandtabs(4)
        if not row.strip():
            result.append(r'\smallskip');continue
        indent=len(row)-len(row.lstrip(' '))
        line=''.join(ESC.get(c,c) for c in row.strip())
        result.append((r'\hspace*{'+str(min(16,indent)*.5)+'em}' if indent else '')+line+r'\par')
    return '\n'.join(result)

def definitions(s):
    for m in DEF.finditer(s):
        name,arity=m.groups()
        end=endgroup(s,m.end()-1)
        if not end:continue
        opts=re.sub(r'(?<!\\)%[^\n]*','',s[m.end():end-1])
        if not re.search(r'(?:^|,)\s*listing only\s*(?:,|$)',opts):continue
        # Only translate simple listing-only frames. Keep unrelated definitions intact.
        start=re.search(r'(?:^|,)\s*listing options\s*=\s*\{',opts)
        if start:
            e=endgroup(opts,start.end()-1)
            if not e:continue
            opts=opts[:start.start()]+opts[e:]
        opts=re.sub(r'(?:^|,)\s*listing only\s*(?=,|$)','',opts)
        if re.search(r'listing |minted ',opts):continue
        if 'breakable' not in opts and (r'\tcbuselibrary' in s and 'breakable' in s or r'\usepackage[most]{tcolorbox}' in s):
            opts='breakable,'+opts.strip().strip(',')
        yield name,int(arity or 0),opts.strip().strip(',')

def frame(m,defs):
    name,head,body=m.group('name','head','body')
    if not CJK.search(body):return m[0]
    if name=='lstlisting':
        # Keep native listing captions, labels, syntax highlighting and indentation.
        if ('escape' in head or 'mathescape' in head or 'texcl' in head or
            '(*@' in body or '@*)' in body or head.strip() and not re.fullmatch(r'\s*\[.*\]\s*',head)):
            return m[0]
        # Avoid using this for literal source code containing non-CJK syntax changes.
        head=head.strip()
        start=r'\begin{lstlisting}['+((head[1:-1]+',') if head else '')+r'escapeinside={(*@}{@*)},breaklines=true]'
        body=re.sub('['+CJK.pattern[1:-1]+']{1,6}',lambda x:'(*@'+x[0]+'@*)',body)
        return start+'\n'+body+r'\end{lstlisting}'
    if name not in defs:return m[0]
    arity,opts=defs[name];args=[]
    for _ in range(arity):
        head=head.lstrip()
        if not head.startswith('{'):return m[0]
        j=endgroup(head,0)
        if not j:return m[0]
        args.append(head[1:j-1]);head=head[j:]
    if head.strip() and not head.lstrip().startswith('%'):return m[0]
    opts=re.sub(r'#([1-9])',lambda a:args[int(a[1])-1] if int(a[1])<=len(args) else a[0],opts)
    if '#' in opts:return m[0]
    return (r'\begin{tcolorbox}['+(opts+',' if opts else '')+r'fontupper=\small\ttfamily,'
            r'before upper={\raggedright\setlength{\parindent}{0pt}\setlength{\parskip}{1.2pt}\sloppy}]'
            +'\n'+literal_body(body)+'\n'+r'\end{tcolorbox}')

def fix_listings(dest):
    files={}
    defs={}
    for p in dest.rglob('*.tex'):
        s=p.read_text('utf8',errors='replace')
        if '\ufffd' in s:continue
        for name,n,opts in definitions(LITERAL.sub('',s)):
            if name in defs:defs[name]=None
            else:defs[name]=(n,opts)
        if '\\begin{' in s:files[p]=s
    defs={k:v for k,v in defs.items() if v is not None}
    names='|'.join(['lstlisting','verbatim','verbatim\\*','Verbatim','comment','minted',*defs])
    pat=re.compile(r'^[ \t]*\\begin\{(?P<name>'+names+r')\}(?P<head>[^\n]*)\n(?P<body>.*?)^[ \t]*\\end\{(?P=name)\}',re.M|re.S)
    count=0
    for p,s in files.items():
        def convert(m):
            nonlocal count
            new=frame(m,defs)
            if new!=m[0]:count+=1
            return new
        fixed=pat.sub(convert,s)
        if fixed!=s:
            write(p,fixed)
            print('FIX 中文示例框 '+str(p.relative_to(dest)),flush=True)
    return count

def diagnostic(lines):
    for line in lines:
        m=re.match(r'^(.+?\.[a-zA-Z0-9_-]+):(\d+):\s*(.*)',line)
        if m and 'Fatal error occurred' not in line:
            if 'Invalid UTF-8' in line and m[1].endswith('.listing'):
                return f'代码框无法显示中文（{m[1]} 第 {m[2]} 行）。'+m[3]
            return line
        if line.startswith(('! ','I couldn','I found no','Illegal,','Repeated entry','A level-','You can','I was expecting')):return line
    return next((l for l in reversed(lines) if l.strip() and 'Transcript written' not in l),'未生成 PDF')
