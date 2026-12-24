"""Worker for the Zotero extension. Never opens the Zotero database."""
import json, os, re, sys, subprocess, traceback
from html.parser import HTMLParser
from pathlib import Path

class Citation(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        if tag == 'meta':
            a = dict(attrs)
            self.meta.setdefault(a.get('name'), []).append(a.get('content', ''))

def fetch(kind, path):
    subprocess.run(['curl.exe','-fsSL','--max-time','180','--retry','2',
                    'https://arxiv.org/'+kind+'/'+ident,'-o',str(path)],check=True)

def valid(path):
    if not path.is_file():
        return False
    with path.open('rb') as f:
        if f.read(5)!=b'%PDF-':
            return False
        f.seek(max(0,path.stat().st_size-2048))
        return b'%%EOF' in f.read()

def run():
    if action=='models':
        sys.path.insert(0,str(Path(__file__).with_name('engine.pyz')))
        from codex_runtime import native_models
        return dict(models=native_models())
    if not re.fullmatch(r'[0-9]{4}\.[0-9]{4,5}(v[1-9][0-9]*)?',ident):
        raise ValueError('无效 arXiv 编号')
    if action=='meta':
        page = folder/'abs.html'
        fetch('abs',page)
        parser=Citation()
        parser.feed(page.read_text('utf8'))
        m=parser.meta
        return dict(title=m['citation_title'][0],authors=m['citation_author'],
                    date=m.get('citation_date',[''])[0].replace('/','-'))
    if action=='pdf':
        path=folder/(ident+'.pdf')
        fetch('pdf',path)
    elif action=='zh':
        root=Path(os.environ['LOCALAPPDATA'])/'LunaPaper'/'data'
        suffix='-luna' if model=='gpt-6-luna' else '-'+model
        sys.path.insert(0,str(Path(__file__).with_name('engine.pyz')))
        from translation_library import destination,refresh_index
        refresh_index()
        path=destination(ident+suffix+'-zh.pdf')
        if valid(path):
            return dict(path=str(path),usage=dict(summary="已复用本地译稿 · 0 token",
                                                    details="已有完整中文 PDF，未调用翻译模型。"))
        else:
            env=dict(os.environ,HJFY_DATA=str(root),HJFY_MODEL=model,HJFY_MODEL_SUFFIX=suffix,
                     PYTHONUTF8='1',LUNA_ARCHIVE=str(Path(__file__).with_name('engine.pyz')),
                     HJFY_USAGE_PATH=str(folder/'usage.json'))
            subprocess.run([sys.executable,env['LUNA_ARCHIVE'],'--worker','hjfy',ident],
                           check=True,env=env)
    else:
        raise ValueError(action)
    if not valid(path):
        raise ValueError('无效或不完整的 PDF')
    result=dict(path=str(path))
    if action=='zh':
        try:
            usage=json.loads((folder/'usage.json').read_text('utf8'))
            result['usage']={k:usage[k] for k in ('summary','details')}
        except (OSError,ValueError,KeyError,TypeError):
            pass
    return result

if __name__=='__main__':
    action,ident,dest=sys.argv[1:4]
    model=sys.argv[4] if len(sys.argv)>4 else 'gpt-6-luna'
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*',model):
        raise ValueError('Invalid model')
    folder=Path(dest).parent
    with (folder/'worker.log').open('a',encoding='utf8') as log:
        os.dup2(log.fileno(),1)
        os.dup2(log.fileno(),2)
        try:
            result=run()
        except Exception as exc:
            traceback.print_exc(file=log)
            result={'error':str(exc)}
        Path(dest).write_text(json.dumps(result),encoding='utf8')
