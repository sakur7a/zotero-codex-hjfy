from pathlib import Path
import sys,os,re,tarfile,subprocess as sp,shutil,zipfile,time
from jobfiles import claim,mutex
if os.environ.pop('LUNA_WAIT',None)=='1' and sys.stdin.read(1)!='1':sys.exit(1)
started=time.monotonic()
root=Path(os.getenv('HJFY_DATA',Path(__file__).resolve().parent))
def command(name):
    if os.getenv('LUNA_ARCHIVE'):return [sys.executable,os.environ['LUNA_ARCHIVE'],'--worker',name]
    return [sys.executable,root/(name+'.py')]
if len(sys.argv)>1:
    ar=re.fullmatch(r'https?://(?:www\.)?arxiv.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?/?(?:[?#].*)?',sys.argv[1].strip(),re.I)
    if ar:sys.argv[1]=ar[1]
if len(sys.argv)>1 and (sys.argv[1].lower().endswith('.pdf') or sys.argv[1].startswith('https://aclanthology.org/')):
    claim('url:'+sys.argv[1]);sys.exit(sp.call(command('pdf_translate')+sys.argv[1:]))
ident=sys.argv[1].strip().rstrip('/').split('/')[-1] if len(sys.argv)>1 else ''
if not re.fullmatch(r'\d{4}\.\d{4,5}(v\d+)?',ident):sys.exit('请输入 arXiv ID 或 abs 链接')
claim('arxiv:'+ident)
base=root/'work'
model=os.getenv('HJFY_MODEL','gpt-6-luna')
suffix='-luna' if model=='gpt-6-luna' else os.getenv('HJFY_MODEL_SUFFIX','')
if not re.fullmatch(r'(-[a-zA-Z0-9_.-]+)?',suffix):sys.exit('Invalid model suffix')
job=base/ident
if suffix:
    original=job/'paper'
    job=base/(ident+suffix)
    if original.is_dir() and not (job/'paper').exists():
        job.mkdir(exist_ok=True,parents=True)
        import tempfile
        stage=Path(tempfile.mkdtemp(dir=job))
        shutil.copytree(original,stage,dirs_exist_ok=True);stage.replace(job/'paper')
job.mkdir(exist_ok=True,parents=True)
from translation_library import destination
def fetch(url,target):
    sp.run(['curl.exe','--fail','--retry','3','-LsS',url,'-o',str(target)],check=True)
with mutex('engine'):
  if not list((base/'bin').rglob('hjfy-pdflatex.exe')):
    fetch('https://github.com/nwind/hjfy-pdflatex/releases/download/v0.1.4/hjfy-pdflatex-v0.1.4-windows-x86_64.zip',base/'bin.zip')
    import hashlib
    if hashlib.sha256((base/'bin.zip').read_bytes()).hexdigest()!='8c3aed53b98202f0a7417da5ba86b89a6c0f4cca64412d3f02c5b8918db991a3':sys.exit('引擎压缩包校验失败')
    import tempfile
    stage=Path(tempfile.mkdtemp(dir=base))
    with zipfile.ZipFile(base/'bin.zip') as z:z.extractall(stage)
    if not (base/'bin').exists():stage.replace(base/'bin')
    else:shutil.copytree(stage,base/'bin',dirs_exist_ok=True)
if not (job/'paper').exists() or not any((job/'paper').rglob('*.tex')):
    fetch('https://arxiv.org/src/'+ident,job/'src.tar.gz')
    with tarfile.open(job/'src.tar.gz') as t:
        if any(not (m.isfile() or m.isdir()) for m in t):sys.exit('不支持含链接的归档')
        import tempfile
        stage=Path(tempfile.mkdtemp(dir=job))
        t.extractall(stage,filter='data')
        if not (job/'paper').exists():stage.replace(job/'paper')
        else:shutil.copytree(stage,job/'paper',dirs_exist_ok=True)
from texentry import entry
try:main=entry(job/'paper')
except ValueError as exc:sys.exit('DETAIL '+str(exc))
os.environ['HJFY_ENTRY']=str(main.relative_to(job/'paper'))
print('ENTRY',os.environ['HJFY_ENTRY'],flush=True)
os.environ['HJFY_JOB']=str(job)
if '--build' not in sys.argv:sp.run(command('translate'),check=True)
name=ident+suffix
(job/'zh/id').write_text(name)
print('BUILD',flush=True);sp.run(command('build'),check=True)
if '--build' not in sys.argv:
    from translation_usage import built
    built(job/'batches',started)
print('RESULT',destination(f'{name}-zh.pdf'),flush=True)

