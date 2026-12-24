"""Extract translatable spans without giving the model control of TeX syntax."""
import re
from collections import Counter
from compat import endgroup
from references import regions

# Inline syntax stays inside its sentence as a numbered opaque token.
TOKEN = re.compile(r'\[\[[HC]\d+\]\]')
COMMAND = re.compile(r'\\([a-zA-Z@]+|.)(\*?)', re.S)
BLOCK = re.compile(r'\\begin\s*\{(equation|alignat|align|gather|multline|displaymath|math|eqnarray|'
                   r'flalign|verbatim|Verbatim|lstlisting|minted|tikzpicture|picture|comment|'
                   r'algorithmic|filecontents|tcblisting|pgfpicture|split|aligned|cases)(\*?)\}')
TEXT = set('twocolumn icmltitle icmltitlerunning runningtitle title subtitle abstract caption captionof subcaption part chapter section subsection subsubsection paragraph subparagraph emph textbf textit textnormal textsl textrm textsf textsc textup underline footnote footnotetext thanks item mbox makebox shortstack keywords hl sout emph'.split())
BREAK = set('begin end item par noindent maketitle input include includegraphics bibliography documentclass usepackage newcommand renewcommand providecommand def newenvironment renewenvironment author affiliation address date'.split())
PREFIX_ARGS = {'href':1,'textcolor':1,'colorbox':1,'multicolumn':2,'multirow':2,'captionof':1,'resizebox':2}
SPECIAL = re.compile(r'\\|%|\$|[{}&#_^~]|(?:\r?\n[ \t]*){2,}|https?://[^\s{}]+|\[\[[HC]\d+\]\]|(?:\d+(?:[.,]\d+)*)(?:(?:pt|em|ex|in|mm|cm|bp|pc|sp|mu)\b|\\%)?')


def arg_end(s, pos):
    i=pos
    while i<len(s) and s[i] in ' \t\r\n':
        i+=1
    if s[i:i+1]=='{':
        return endgroup(s,i) or len(s)
    if s[i:i+1]=='[':
        j=i+1
        while j<len(s):
            if s[j]=='\\': j+=2
            elif s[j]=='{': j=endgroup(s,j) or len(s)
            elif s[j]==']': return j+1
            else: j+=1
    return pos


def token_end(s, m):
    i=m.start()
    token=m[0]
    if token=='%':
        stop=s.find('\n',i)
        return (len(s) if stop<0 else stop+1),True
    if token=='$' or s.startswith((r'\(',r'\['),i):
        left='$$' if s.startswith('$$',i) else s[i:i+2] if token=='\\' else '$'
        right={r'\(':r'\)',r'\[':r'\]'}.get(left,left)
        pos=i+len(left)
        while True:
            pos=s.find(right,pos)
            if pos<0:
                return len(s),True
            if pos==0 or s[pos-1]!='\\' or s[pos-2:pos]=='\\\\':
                return pos+len(right),left in ('$$',r'\[')
            pos+=len(right)
    if token!='\\':
        return m.end(),token in '{}&' or '\n' in token
    env=BLOCK.match(s,i)
    if env:
        close=re.compile(r'\\end\s*\{'+re.escape(env[1]+env[2])+r'\}').search(s,env.end())
        return (close.end() if close else len(s)),True
    cmd=COMMAND.match(s,i)
    if not cmd:
        return i+1,True
    name=cmd[1]
    j=cmd.end()
    if name in ('vbox','hbox','vtop','halign','valign'):
        # 'to' and 'spread' are TeX primitives here, not prose.
        spec=re.match(r'\s*(?:to|spread)\b\s*(?:[+-]?(?:\d+\.?\d*|\.\d+)\s*)?(?:\\[A-Za-z@]+|(?:true\s*)?(?:pt|em|ex|in|mm|cm|bp|pc|sp|mu|dd|cc)\b)',s[j:])
        return j+(spec.end() if spec else 0),True
    if name=='verb' and j<len(s):
        stop=s.find(s[j],j+1)
        return (stop+1 if stop>=0 else len(s)),False
    if name in ('def','gdef','edef','xdef'):
        opening=s.find('{',j)
        if opening>=0:
            return endgroup(s,opening) or len(s),True
    if name in ('let','newif'):
        stop=s.find('\n',j)
        return (stop if stop>=0 else len(s)),True
    if not name.isalpha():
        return j,name=='\\'
    if name in ('vskip','hskip','kern','mkern'):
        length=re.match(r'\s*[+-]?(?:\d+\.?\d*|\.\d+)\s*(?:pt|em|ex|in|mm|cm|bp|pc|sp|mu)',s[j:])
        return j+(length.end() if length else 0),True
    if name=='begin':
        j=arg_end(s,j)
        if re.match(r'\\begin\s*\{(?:tabular\*?|tabularx|array|longtable|tabularray|multicols|minipage|adjustbox|wrapfigure|wraptable|subfigure|subtable)\}',s[i:j]):
            for _ in range(3):
                if not re.match(r'[ \t]*[\[{]',s[j:]): break
                j=arg_end(s,j)
        elif re.match(r'[ \t]*\[',s[j:]):
            j=arg_end(s,j)
        return j,True
    if name in PREFIX_ARGS:
        for _ in range(PREFIX_ARGS[name]):
            j=arg_end(s,j)
        return j,True
    if name in TEXT:
        if name not in ('item','twocolumn') and s[j:j+1]=='[':
            j=arg_end(s,j)
        return j,True
    if name in ('newcommand','providecommand','renewcommand','DeclareRobustCommand'):
        macro=re.match(r'\s*\\[A-Za-z@]+',s[j:])
        if macro: j+=macro.end()
    # Opaque macro arguments include citations, file paths, definitions and metadata.
    while True:
        if s[j:j+1] in ('\n','\r') and name not in BREAK: break
        k=arg_end(s,j)
        if k==j: break
        j=k
        if name in ('end','input','include','label'): break
    return j,name in BREAK or '\n' in s[i:j]


def valid_tokens(original, translated):
    before=TOKEN.findall(original)
    after=TOKEN.findall(translated)
    return (Counter(before)==Counter(after)
            and [v for v in before if v[2]=='H']==[v for v in after if v[2]=='H'])


INLINE = re.compile(r'\\(?:textbf|textit|emph|textnormal|textrm|textsf|textsc|textup|underline|mbox|textsl)\s*\{')
TITLE = re.compile(r'\\(?:icmltitle|title|subtitle)\s*\{')


def inline_marks(source):
    """Keep sentence-internal typography, names and title breaks in one block."""
    marks={}
    for m in INLINE.finditer(source):
        stop=endgroup(source,m.end()-1)
        if stop and stop-m.start()<1500:
            marks[m.start()]=m.end()
            marks[stop-1]=stop
    for m in TITLE.finditer(source):
        stop=endgroup(source,m.end()-1)
        if stop:
            for br in re.finditer(r'\\\\(?:\[[^]]*\])?',source[m.end():stop]):
                marks[m.end()+br.start()]=m.end()+br.end()
    return marks


def hints(piece):
    """Bounded read-only meanings of tokens, never pasted into translated TeX."""
    text,values=piece
    result={}
    for token,value in zip(TOKEN.findall(text),values):
        if len(value)>90 or '\n' in value:
            continue
        if value.startswith('\\\\'): value='line break'
        elif INLINE.fullmatch(value): value='format start'
        elif value=='}': value='format end'
        elif value=='~': value='space'
        elif value.startswith('\\') and not re.match(r'\\(?:%|[Cc]ite|ref|eqref|[()]|[A-Za-z]+$)',value):
            continue
        result[token]=value
    return result


def extract(source):
    """Return alternating literal strings and (model text, protected fragments)."""
    marks=inline_marks(source)
    parts=[]
    pending=[]
    def flush():
        if not pending: return
        first=next((i for i,(t,opaque) in enumerate(pending) if not opaque and t.strip()),len(pending))
        parts.extend(v for v,_ in pending[:first])
        del pending[:first]
        trailing=[]
        while pending and (pending[-1][1] or not pending[-1][0].strip()):
            trailing.append(pending.pop()[0])
        if pending:
            protected=[]
            text=''
            for value,opaque in pending:
                if opaque:
                    kind='C' if re.match(r'\\(?:[Cc]ite\w*|parencite|textcite|autocite)\*?[\s\[{]',value) else 'H'
                    text+=f'[[{kind}{len(protected)}]]'
                    protected.append(value)
                else: text+=value
            if re.search(r'[a-zA-Z]{2}',TOKEN.sub('',text)):
                parts.extend([text[:len(text)-len(text.lstrip())],(text.strip(),protected),text[len(text.rstrip()):]])
            else:
                parts.append(''.join(v for v,_ in pending))
        parts.extend(reversed(trailing))
        pending.clear()
    pos=0
    for start,stop in sorted(regions(source))+[(len(source),len(source))]:
        if start<pos:
            parts.append(source[pos:stop])
            pos=max(stop,pos)
            continue
        while pos<start:
            m=SPECIAL.search(source,pos,start)
            end=m.start() if m else start
            for chunk in re.split(r'(?<=[.!?])(?=\s)',source[pos:end]):
                if sum(len(v) for v,_ in pending)+len(chunk)>2400: flush()
                if chunk: pending.append((chunk,False))
            if not m: break
            pos,boundary=(marks[m.start()],False) if m.start() in marks else token_end(source,m)
            pos=min(pos,start)
            if boundary:
                flush()
                parts.append(source[m.start():pos])
            else:
                pending.append((source[m.start():pos],True))
        flush()
        parts.append(source[start:stop])
        pos=stop
    return parts


def restore(piece, translated):
    original,protected=piece
    if not valid_tokens(original,translated):
        raise ValueError('保护标记缺失、重复或乱序')
    if re.search(r'[\\{}$%#&_^~]',translated):
        raise ValueError('译文含新增 TeX 控制字符')
    return TOKEN.sub(lambda m:protected[int(m[0][3:-2])],translated)
