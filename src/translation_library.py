"""Shared, local PDF library. Zotero-managed attachments are never edited."""
from pathlib import Path
from ai_terminology import read_resource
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

def display_tag(tag):
    match = re.fullmatch(r"(luna|gpt-[A-Za-z0-9_.-]+?)(?:-v(\d+\.\d+\.\d+))?",tag)
    if match:
        model = "gpt-6-luna" if match[1]=="luna" else match[1]
        return model, model+(" · v"+match[2] if match[2] else "")
    return tag,tag or "—"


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
            model,version=display_tag(tag)
            source=(f'<a class="link" href="https://arxiv.org/abs/{ident}" aria-label="打开 arXiv {ident}">'
                    f'{ident} <svg><use href="#open"/></svg></a>') if match else ident
            base=match[1] if match else ''
            row=(f'<tr><td><div class="file"><svg aria-hidden="true"><use href="#paper"/></svg><div>'
                 f'<a href="{href}" class="title" data-base="{base}" data-model="{escape(model)}">{escape(text)}</a>'
                 f'<small>{escape(pdf.name)}</small></div></div></td><td>{source}</td>'
                 f'<td>{escape(version)}</td><td><time>{date}</time></td></tr>')
            rows.append((stat.st_mtime_ns,row))
        body=''.join(r for _,r in sorted(rows,reverse=True))
        write(cache,json.dumps(titles,ensure_ascii=False))
        template=read_resource('library.html').replace('<!--logo-->',read_resource('mark.svg'))
        write(LIBRARY/INDEX,template.replace('<!--count-->',str(len(rows))).replace('<!--ids-->',str(len(ids))).replace('<!--rows-->',body))
    return LIBRARY/INDEX

def refresh_index():
    try:
        rebuild()
    except Exception as exc:
        print('WARN 译文索引更新失败：',exc,flush=True)
