"""Zotero 10 desktop only. Keep credentials outside the app folder."""
import json,os,hashlib,re,unicodedata
from pathlib import Path
import urllib.request as req,urllib.parse as url,urllib.error
import win32crypt
BASE='http://127.0.0.1:23119/api/'
ITEMS='users/0/items'
class LocalOnly(req.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
class Zotero:
    def __init__(self):
        self.http=req.build_opener(req.ProxyHandler({}),LocalOnly())
        self.sid=None
        self.get(ITEMS+'/top?limit=1')
        if not self.sid:raise RuntimeError('需 Zotero 10 本地 API')
        self.file=Path(os.environ['LOCALAPPDATA'])/'LunaPaper'/(hashlib.sha256(self.sid.encode()).hexdigest()+'.dat')
        self.key=None
        if self.file.exists():self.key=win32crypt.CryptUnprotectData(self.file.read_bytes(),None,None,None,1)[1].decode()
    def request(self,path,data=None,headers=None,timeout=30):
        h={'Zotero-API-Version':'3',**(headers or {})}
        if self.sid:h['Zotero-Server-ID']=self.sid
        if isinstance(data,(list,dict)):
            h['Content-Type']='application/json'
            data=json.dumps(data,ensure_ascii=False).encode()
        try:
            with self.http.open(req.Request(BASE+path,data,headers=h),timeout=timeout) as r:
                self.sid=self.sid or r.headers.get('Zotero-Server-ID')
                b=r.read()
                return json.loads(b) if b and 'json' in r.headers.get('Content-Type','') else b.decode()
        except urllib.error.HTTPError as e:
            if e.code==401:
                self.key=None
                self.file.unlink(missing_ok=True)
            raise RuntimeError('Zotero HTTP %s '%e.code+e.read(220).decode(errors='replace')) from None
    def get(self,path):return self.request(path)
    def authorize(self):
        if not self.key:
            print('请在 Zotero 中授权 Codex HJFY',flush=True)
            auth=self.request('local/authorize',{'appName':'Codex HJFY'},timeout=600)
            self.key=auth['key']
            if auth['remember']:
                self.file.parent.mkdir(exist_ok=True,parents=True)
                self.file.write_bytes(win32crypt.CryptProtectData(self.key.encode(),'Codex HJFY',None,None,None,1))
            else:self.once=True
    def write(self,path,data,headers=None):
        self.authorize()
        key=self.key
        if getattr(self,'once',False):self.key=None;self.once=False
        return self.request(path,data,{'Zotero-API-Key':key,**(headers or {})},120)
    def many(self,path,params=None):
        start=0
        while True:
            chunk=self.get(path+'?'+url.urlencode({**(params or {}),'start':start,'limit':100}))
            for r in chunk:yield r['data']
            if len(chunk)<100:return
            start+=len(chunk)
    def search(self,q):
        return [r for r in self.many(ITEMS+'/top',{'q':q,'qmode':'everything'}) if r['itemType'] not in ('attachment','note','annotation') and not r.get('deleted')]
    def children(self,k):return [r for r in self.many(ITEMS+'/'+k+'/children') if r.get('contentType')=='application/pdf' and not r.get('deleted')]
    def local(self,k):
        s=url.urlparse(self.get(ITEMS+'/'+k+'/file/view/url'))
        if s.scheme!='file' or s.netloc:raise ValueError('附件没有本地路径')
        return Path(req.url2pathname(s.path))
    def match(self,source,base=Path(__file__).parent):
        src=str(source)
        ar=re.fullmatch(r'(?:https?://(?:www\.)?arxiv.org/(?:abs|pdf)/)?(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?/?',src,re.I)
        if ar:
            num=ar[1]
            return [r for r in self.search(num) if re.search(r'(?<!\d)'+re.escape(num)+r'(?!\d)',' '.join(str(r.get(k,'')) for k in ('DOI','url','archiveID','extra','number')))]
        if src.startswith('https://aclanthology.org/'):
            src=src.rstrip('/').removesuffix('.pdf')+'.pdf'
        if src.startswith('https://'):
            path=base/'work'/(hashlib.sha256(src.encode()).hexdigest()[:14]+'.pdf')
        else:path=Path(src)
        if not path.is_file():return []
        digest=hashlib.md5(path.read_bytes()).hexdigest()
        import pymupdf
        norm=lambda t:re.sub(r'\W','',unicodedata.normalize('NFKC',t).casefold())
        with pymupdf.open(path) as doc:
            title=norm(doc.metadata.get('title') or '')
            top=norm(doc[0].get_text()[:650])
        candidates=[]
        for r in self.many(ITEMS+'/top'):
            t=norm(r.get('title',''))
            if len(t)>=22 and (t==title or t in top) and r['itemType'] not in ('attachment','note','annotation') and not r.get('deleted'):candidates.append(r)
        hits=[]
        for r in candidates:
            for a in self.children(r['key']):
                if a.get('md5')==digest:
                    hits.append(r);break
                if a.get('filename')==path.name:
                    try:
                        if self.local(a['key']).resolve()==path.resolve():hits.append(r);break
                    except (RuntimeError,OSError,ValueError):pass
        return hits or [r for r in candidates if norm(r['title'])==title]
    def attach(self,parent,path,route):
        if not re.fullmatch('[A-Z0-9]{8}',parent):raise ValueError('无效条目')
        p=self.get(ITEMS+'/'+parent)['data']
        if p.get('deleted') or p['itemType'] in ('attachment','note','annotation'):raise ValueError('必须选择文献主条目')
        path=Path(path)
        raw=path.read_bytes()
        if not raw.startswith(b'%PDF-'):raise ValueError('译稿不是 PDF')
        name=f'Luna-{parent}-{route}-zh.pdf'
        title='中文译文 · Luna · '+route
        key=None
        for c in self.children(parent):
            if c.get('filename')!=name and c.get('title')!=title:continue
            try:exists=self.local(c['key']).is_file()
            except RuntimeError:exists=False
            if exists:return '已有中文附件，已跳过'
            if c.get('filename')==name and c.get('title')==title and c.get('linkMode')=='imported_file' and not c.get('md5'):key=c['key']
            else:raise RuntimeError('已有同名附件，请检查本地同步状态')
        if not key:
            res=self.write(ITEMS,[dict(itemType='attachment',linkMode='imported_file',parentItem=parent,title=title,filename=name,contentType='application/pdf')])
            if res.get('failed'):raise RuntimeError(str(res['failed']))
            key=res['successful']['0']['key']
        dest=ITEMS+'/'+key+'/file'
        headers={'Content-Type':'application/x-www-form-urlencoded','If-None-Match':'*'}
        params=dict(md5=hashlib.md5(raw).hexdigest(),filename=name,filesize=len(raw),mtime=int(path.stat().st_mtime*1000),contentType='application/pdf')
        auth=self.write(dest,url.urlencode(params).encode(),headers)
        if not auth.get('exists'):
            token=auth['uploadKey']
            self.request('local/uploads/'+url.quote(token,safe=''),raw,{'Content-Type':'application/pdf'},120)
            self.write(dest,url.urlencode({'upload':token}).encode(),headers)
        if self.get(ITEMS+'/'+key)['data']['parentItem']!=parent or self.local(key).read_bytes()!=raw:raise RuntimeError('附件核验失败')
        return '已添加并核验中文附件'
