from jobfiles import write,publish
from pathlib import Path
import subprocess as sp, os, shutil,re
root=Path(os.getenv('HJFY_DATA',Path(__file__).resolve().parent))
dest=Path(os.getenv('HJFY_JOB',root/'work'))/'zh'
from texcheck import verify
from texentry import legacy_minted,sources
from compat import fix_listings,diagnostic
import tempfile,atexit
job=dest.parent
paper=job/'paper'
job_id=dest/'id'
entry=Path(os.getenv('HJFY_ENTRY','main.tex'))
if not (dest/entry).is_file():raise SystemExit('DETAIL 译稿尚未生成，无法仅重新排版。')
# Never patch the model outputs. Keep diagnostics in the persistent job directory.
logdir=job/'build-logs'
logdir.mkdir(exist_ok=True)
tmp=tempfile.TemporaryDirectory(prefix='lp-',dir=job)
atexit.register(tmp.cleanup)
scratch=Path(tmp.name)
shutil.copytree(dest,scratch,dirs_exist_ok=True,ignore=shutil.ignore_patterns(
    '*.trace','*.codex.txt','*.part','*.aux','*.blg','*.log','*.out','*.brf','*.toc',
    'cn.listing','cn.pdf','cn.bbl','pass?.txt','refs.txt'))
verify(paper,scratch,sources((paper/entry).parent,paper/entry))
main=scratch/entry
dest=main.parent
legacy_minted(dest)
fix_listings(dest)
exe=next((root/'work/bin').rglob('hjfy-pdflatex.exe'))
fonts=Path(os.environ['LOCALAPPDATA'])/'Microsoft/Windows/Fonts'
args=[str(exe),'-fmt=pdflatex','-progname=pdflatex','-no-shell-escape','-interaction=nonstopmode','-halt-on-error','-file-line-error']
for flag,weight in [('serif','Regular'),('serif-bold','Bold')]:
    f=fonts/f'SourceHanSerifCN-{weight}.otf'
    if f.exists():os.environ['HJFY_CJK_'+flag.upper().replace('-','_')]=str(f)
exp=dest/'sec/4_exp.tex'
if exp.exists() and 'Qwen-Image-Layered' in exp.read_text('utf8'):
    write(exp,exp.read_text('utf8').replace(r'width=0.48\textwidth',r'width=\columnwidth').replace('p{0.2cm}','p{0.40cm}').replace('m{1cm}','m{1.2cm}').replace('p{5.5cm}','p{6.1cm}'))
style=dest/'cvpr.sty'
if style.exists():
    style_temp=style.with_suffix('.sty.part')
    style_temp.write_bytes(style.read_bytes().replace(br'\bf Abstract',r'\bf 摘要'.encode()).replace(br'\it\ignorespaces',br'\normalfont\ignorespaces'))
    style_temp.replace(style)
src=main.read_text('utf8')
loc=r'''\ifdefined\crefname
\crefname{section}{章节}{章节}
\Crefname{section}{章节}{章节}
\crefname{figure}{图}{图}
\Crefname{figure}{图}{图}
\crefname{table}{表}{表}
\Crefname{table}{表}{表}
\fi
\ifdefined\eg\def\eg{例如}\fi
\ifdefined\abstractname\renewcommand{\abstractname}{摘要}\fi
\renewcommand{\figurename}{图}
\renewcommand{\tablename}{表}
\ifdefined\refname\renewcommand{\refname}{参考文献}\fi
\setlength{\emergencystretch}{1em}
'''
compiled=re.sub(r'(?m)^([ \t]*)\\begin\s*\{document\}',lambda m:m[0]+'\n'+loc,src,count=1)
(dest/'cn.tex').write_text(compiled,encoding='utf8')
bbl=main.with_suffix('.bbl')
use_bbl=bbl.is_file() and not any(dest.rglob('*.bib'))
if use_bbl and bbl!=dest/'cn.bbl':shutil.copyfile(bbl,dest/'cn.bbl')
def run(cmd,name):
    with open(logdir/name,'wb') as stream:
        proc=sp.run(cmd,cwd=dest,stdout=stream,stderr=sp.STDOUT)
    if proc.returncode:
        lines=(logdir/name).read_text('utf8',errors='replace').splitlines()
        reason=diagnostic(lines)
        print('DETAIL 排版失败：'+(reason or '请查看编译记录')[:220],flush=True)
        print('DETAIL '+str(logdir/name),flush=True)
        print('\n'.join(lines[-16:]),flush=True)
        proc.check_returncode()
run(args+['cn.tex'],'pass1.txt')
# ICML replaces an over-long header with a literal error string. Shorten only that header.
if 'Title exceeds size limitations for running head' in (logdir/'pass1.txt').read_text('utf8',errors='replace'):
    short=re.sub(r'(?m)^(\\icmltitlerunning\s*\{)([A-Za-z][A-Za-z0-9 .-]{1,42})[:：][^{}\n]+\}',r'\1\2}',compiled,count=1)
    if short!=compiled:
        write(dest/'cn.tex',short)
        print('FIX 缩短 ICML 页眉，首页标题保留',flush=True)
if not use_bbl and r'\bibdata' in (dest/'cn.aux').read_text('utf8'):
    run(['bibtex','cn'],'refs.txt')
for i in range(2,6):
    run(args+['cn.tex'],f'pass{i}.txt')
    if i>=3 and not re.search('Label.*may have changed|Rerun to get|Rerun to fix', (dest/'cn.log').read_text('utf8',errors='replace')):break
shutil.copyfile(dest/'cn.log',logdir/'cn.log')
log=(dest/'cn.log').read_text('utf8',errors='replace')
issues=re.findall(r'(?m)^.*(?:Warning: (?:Reference|Citation) .+ undefined|^Missing character:|^LaTeX Warning: Label .+ multiply defined).*$',log)
if issues:print('WARN 有未解析引用、重复标签或缺字，请查看排版日志',flush=True)
print('\n'.join(issues[:8]+[l for l in log.splitlines() if 'Output written' in l or 'Overfull' in l][:12]))
try:
    from translation_library import destination, refresh_index
    publish(dest/'cn.pdf',destination(job_id.read_text().strip()+'-zh.pdf' if job_id.exists() else '2512.15603v1-zh.pdf'))
    refresh_index()
except PermissionError:
    raise SystemExit('DETAIL 无法写入 PDF，请关闭占用译稿的窗口后重试。')

