"""Shared, local PDF library. Zotero-managed attachments are never edited."""
from pathlib import Path
from html import escape
from urllib.parse import quote
from datetime import datetime
import os, json, re, shutil, filecmp
from jobfiles import mutex, write

LIBRARY = Path.home() / 'Documents' / 'Codex HJFY'
DATA = Path(os.environ['LOCALAPPDATA']) / 'LunaPaper' / 'data'
INDEX = '译文索引.html'
ARXIV = re.compile(r'^(\d{4}\.\d{4,5})(v\d+)?(?=-|$)',re.I)

def destination(name, arxiv=True):
    if Path(name).name != name or not name.lower().endswith('.pdf'):
        raise ValueError('无效的译稿文件名')
    match = ARXIV.match(Path(name).stem) if arxiv else None
    folder = LIBRARY/'arXiv'/match[1] if match else LIBRARY/'本地 PDF'
    folder.mkdir(parents=True, exist_ok=True)
    return folder/name

def resolve_old(value):
    path=Path(value)
    if path.parent == DATA/'outputs' and path.suffix.lower()=='.pdf':
        new=destination(path.name)
        if new.is_file():
            return str(new)
    return value

def title(pdf, fallback):
    try:
        import pymupdf
        with pymupdf.open(pdf) as doc:
            blocks=doc[0].get_text('blocks')[:6]
            for b in blocks:
                text=re.sub(r'\s+',' ',b[4]).strip()
                if 6<=len(text)<=160 and re.search(r'[\u4e00-\u9fff]',text) and not text.startswith('摘要'):
                    return re.sub(r'(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])','',text)
    except Exception:
        pass
    return fallback

def migrate():
    # Existing paths stay valid for older versions. Never replace user files.
    marker=DATA/'migrated-library-v1'
    if marker.exists():
        return
    for old in (DATA/'outputs').glob('*.pdf'):
        if not old.is_file() or old.name.endswith('.part.pdf'):
            continue
        new=destination(old.name)
        if new.exists():
            if new.samefile(old) or filecmp.cmp(old,new,shallow=False):
                continue
            # A newer translation may have been published before first migration.
            n=1
            while True:
                archived=new.with_name(f'{new.stem}-历史稿-{n}.pdf')
                if not archived.exists():
                    new=archived
                    break
                if archived.samefile(old) or filecmp.cmp(old,archived,shallow=False):
                    break
                n+=1
            if new.exists():
                continue
        try:
            os.link(old,new)
        except OSError:
            with old.open('rb') as src,new.open('xb') as dst:
                shutil.copyfileobj(src,dst)
            shutil.copystat(old,new)
    marker.touch()

def rebuild():
    with mutex('codex-hjfy-library'):
        LIBRARY.mkdir(parents=True,exist_ok=True)
        DATA.mkdir(parents=True,exist_ok=True)
        migrate()
        cache=DATA/'library-titles.json'
        try:
            previous=json.loads(cache.read_text('utf8'))
        except (OSError,ValueError):
            previous={}
        titles={}
        rows=[]
        ids=set()
        files=list((LIBRARY/'arXiv').glob('*/*.pdf'))+list((LIBRARY/'本地 PDF').glob('*.pdf'))
        for pdf in files:
            if not pdf.is_file() or pdf.name.endswith('.part.pdf'):
                continue
            stat=pdf.stat()
            rel=pdf.relative_to(LIBRARY).as_posix()
            key=f'{rel}:{stat.st_size}:{stat.st_mtime_ns}'
            match=ARXIV.match(pdf.stem) if rel.startswith('arXiv/') else None
            ident=match[0] if match else '本地 PDF'
            if match: ids.add(match[1])
            label=pdf.stem.removesuffix('-zh')
            tag=label[len(ident):].lstrip('-') if match else ''
            tag={'luna':'gpt-6-luna','Guard-raw':'Guard 初稿','Guard-reviewed':'Guard 复核稿','astra-raw':'Astra 初稿'}.get(tag,tag)
            if not match and '-gpt-' in label:
                label,model=label.rsplit('-gpt-',1)
                tag='gpt-'+model
            text=previous.get(key) or title(pdf,label)
            titles[key]=text
            date=datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d')
            href=quote(rel)
            source=f'<a href="https://arxiv.org/abs/{ident}">{ident}</a>' if match else ident
            row=f'<tr><td><a href="{href}">{escape(text)}</a><small>{escape(pdf.name)}</small></td><td>{source}</td><td>{escape(tag or "—")}</td><td>{date}</td></tr>'
            rows.append((stat.st_mtime_ns,row))
        body=''.join(r for _,r in sorted(rows,reverse=True))
        write(cache,json.dumps(titles,ensure_ascii=False))
        write(LIBRARY/INDEX,HTML.replace('<!--count-->',str(len(rows))).replace('<!--ids-->',str(len(ids))).replace('<!--rows-->',body))
    return LIBRARY/INDEX

def refresh_index():
    try:
        rebuild()
    except Exception as exc:
        print('WARN 译文索引更新失败：',exc,flush=True)

HTML="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>译文库 · Codex HJFY</title>
<style>
body{margin:0 auto;padding:4vw;max-width:1120px;color:#183b38;background:#fafbf9;font:15px/1.6 "Microsoft YaHei UI",sans-serif}
header{border-top:3px solid #126457;padding-top:18px;color:#126457;font-weight:600;letter-spacing:.08em}
h1{font-size:32px;margin:20px 0 4px}p,small{color:#627471}p{margin:0 0 22px}
input{font:inherit;padding:12px 16px;border:1px solid #adc3bc;border-radius:8px;width:100%;box-sizing:border-box;background:white}
table{width:100%;border-collapse:collapse;text-align:left;margin-top:20px}
th,td{padding:15px 10px;border-bottom:1px solid #dbe5e2;white-space:nowrap}
th{font-size:13px;color:#526965}td:first-child{white-space:normal;overflow-wrap:anywhere}
a{color:#126457;text-decoration:none}td:first-child a{font-weight:600;color:#153733}
a:hover{text-decoration:underline}small{display:block;margin-top:4px;font:12px/1.6 Consolas,monospace}
tbody tr:hover{background:#eff6f2}section{overflow-x:auto}output{font-size:14px;color:#126457}
@media(max-width:720px){td:first-child{min-width:245px}}
</style><header>CODEX HJFY</header><h1>译文库</h1>
<p><!--count--> 份 PDF · <!--ids--> 个 arXiv 编号　点击标题阅读译文，点击编号查看原文页面。</p>
<input type="search" aria-label="搜索译文" placeholder="搜索标题、文件名、arXiv 编号或模型"><output></output>
<section><table><thead><tr><th>论文与文件名</th><th>来源</th><th>模型或版本</th><th>更新日期</th></tr></thead>
<tbody><!--rows--></tbody></table></section>
<script>
const q=document.querySelector('input');
q.oninput=()=>{
 const terms=q.value.toLowerCase().trim().split(/\\s+/);
 let n=0;
 for(const row of document.querySelectorAll('tbody tr')){
  row.hidden=!terms.every(t=>row.textContent.toLowerCase().includes(t));
  if(!row.hidden)n++;
 }
 document.querySelector('output').textContent=q.value?'找到 '+n+' 份译文':'';
};
</script></html>"""
