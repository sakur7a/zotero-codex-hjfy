"""One worker process tree per paper. All queue mutations happen on the UI thread."""
from pathlib import Path
import os,sys,subprocess as sp,re,uuid,time,threading
from dataclasses import dataclass,field
import win32job,win32api,win32con

def canonical(s):
    s=s.strip().strip('"')
    m=re.fullmatch(r'(?:(?:https?://)?(?:www\.)?arxiv\.org/(?:abs|pdf)/|arxiv:\s*)?(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?/?(?:[?#].*)?',s,re.I)
    if m:return m[1].lower(),'arXiv'
    if re.fullmatch(r'https://aclanthology.org/[\w.-]+/?',s):
        return s.rstrip('/').removesuffix('.pdf')+'.pdf','PDF'
    if re.fullmatch(r'https://[^\s]+\.pdf',s):return s,'PDF'
    if s.lower().endswith('.pdf') and Path(s).is_file():return str(Path(s).resolve()),'PDF'
    raise ValueError('无法识别：'+s[:65])
def parse(text):
    valid=[];bad=[]
    for line in text.splitlines():
        if not line.strip():continue
        try:valid.append(canonical(line));continue
        except (ValueError,OSError):pass
        for word in re.split(r'[,，;；\s]+',re.sub(r'(?i)arxiv:\s+','arxiv:',line.strip())):
            if not word:continue
            try:valid.append(canonical(word))
            except (ValueError,OSError):bad.append(word)
    return valid,bad
@dataclass(eq=False)
class Paper:
    source:str
    route:str
    state:str='等待中'
    detail:str=''
    path:str=''
    log:str=''
    uid:str=field(default_factory=lambda:uuid.uuid4().hex)
    usage:str=''
    proc:object=None
    handle:object=None
    cancel:bool=False
    archiving:bool=False
    @property
    def name(self):
        return self.source.split('/')[-1] if self.source.startswith('https:') else Path(self.source).name
    @property
    def key(self):
        return self.source if self.source.startswith('https:') else os.path.normcase(self.source)
    def record(self):
        return {k:getattr(self,k) for k in ('source','route','state','detail','path','log','uid','usage')}
class Scheduler:
    def __init__(self,root,home,post,finish,changed,limit=3):
        self.root=root;self.home=home;self.post=post;self.finish=finish;self.changed=changed
        self.model="gpt-6-luna";self.limit=limit;self.items=[];self.paused=False
    @property
    def active(self):return [t for t in self.items if t.proc is not None]
    def add(self,source,route):
        task=Paper(source,route)
        old=next((p for p in self.items if p.key==task.key),None)
        if old:return old,False
        self.items.append(task)
        return task,True
    def pump(self):
        for task in self.items:
            if self.paused or len(self.active)>=self.limit:break
            if task.state!='等待中':continue
            try:self.start(task)
            except Exception as ex:
                task.state='失败';task.detail=str(ex)
        self.changed()
    def command(self,t):
        python=Path(sys.executable).with_name('python.exe')
        archive=os.getenv('LUNA_ARCHIVE')
        return [str(python),'-u',*([archive,'--worker','hjfy'] if archive else [str(self.root/'hjfy.py')]),t.source]
    def start(self,t):
        logs=self.home/'logs';logs.mkdir(exist_ok=True,parents=True)
        t.log=str(logs/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:10]+'.log'))
        t.cancel=False;t.detail='准备中';t.state='运行中';t.usage=''
        env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8',HJFY_MODEL=self.model,
                 HJFY_MODEL_SUFFIX='-'+self.model,LUNA_WAIT='1',HJFY_USAGE_PATH=t.log+'.usage.json')
        # The child waits for a byte before launching any compiler or model subprocess.
        job=win32job.CreateJobObject(None,'')
        try:
            limits=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
            limits['BasicLimitInformation']['LimitFlags'] |=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,limits)
            t.proc=sp.Popen(self.command(t),cwd=self.root,env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.STDOUT,encoding='utf8',errors='replace',creationflags=sp.CREATE_NO_WINDOW)
            h=win32api.OpenProcess(win32con.PROCESS_SET_QUOTA|win32con.PROCESS_TERMINATE,False,t.proc.pid)
            try:win32job.AssignProcessToJobObject(job,h)
            finally:h.Close()
            t.handle=job
            t.proc.stdin.write('1');t.proc.stdin.close()
            threading.Thread(target=self.watch,args=(t,),daemon=True).start()
        except Exception:
            if t.proc is not None:
                t.proc.kill();t.proc.wait();t.proc=None
            job.Close();t.handle=None
            raise
    def watch(self,t):
        result='';details=[];last='';proc=t.proc
        try:
            with open(t.log,'w',encoding='utf8') as log:
                for line in proc.stdout:
                    log.write(line);log.flush()
                    line=line.strip()
                    if not line:continue
                    last=line;progress=''
                    if line.startswith('RESULT '):result=line[7:]
                    elif line.startswith(('ESTIMATE ','USAGE ')):self.post(self.measure,t,line.split(' ',1)[1])
                    elif line.startswith('DETAIL '):details.append(line[7:])
                    elif line.startswith('WARN '):details.append(line[5:])
                    elif line.startswith('ENTRY '):progress='主文件 · '+line[6:]
                    elif line.startswith('FILE '):progress='翻译 '+line[5:]
                    elif line.startswith('PDF '):progress='翻译 '+line
                    elif line.startswith('FIX '):progress='修复 · '+Path(line[4:]).name
                    elif line=='BUILD':progress='编译 PDF'
                    elif line=='RENDER':progress='生成 PDF'
                    if progress:self.post(self.progress,t,progress)
            code=proc.wait()
            if code!=0 or not result or not Path(result).is_file():
                result='';details=details or [last or '任务未完成，请查看日志']
        except Exception as e:
            result='';details=[str(e)];proc.kill();proc.wait()
        finally:
            proc.stdout.close()
            self.post(self.complete,t,result,'\n'.join(details))
    def progress(self,t,detail):
        if t.proc and not t.cancel:t.detail=detail;self.changed()
    def measure(self,t,summary):
        if t.proc and not t.cancel:t.usage=summary;self.changed()
    def complete(self,t,path,reason):
        t.handle.Close();t.handle=None;t.proc=None
        if t.cancel:t.state='已取消';t.detail='可继续翻译'
        elif path:t.path=path;t.state='已完成';t.detail=reason or '译稿已保存'
        else:t.state='失败';t.detail=reason
        if t.state=='已完成':self.finish(t)
        self.pump()
    def stop(self,t):
        if t.proc is None:
            if t.state=='等待中':self.items.remove(t)
        elif not t.cancel and t.proc.poll() is None:
            win32job.TerminateJobObject(t.handle,1);t.cancel=True;t.detail='正在取消…'
        self.changed()
    def retry(self,t):
        if not t.proc and not t.archiving and t.state in ('失败','已取消','已暂停'):
            t.state='等待中';t.detail='';t.cancel=False
            self.items.remove(t);self.items.append(t);self.pump()

