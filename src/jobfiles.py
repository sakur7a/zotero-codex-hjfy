"""Windows interprocess locks and interruption-safe file writes."""
import os,hashlib,tempfile,shutil
from pathlib import Path
from contextlib import contextmanager
import win32event,win32api
@contextmanager
def mutex(key,wait=True):
    m=win32event.CreateMutex(None,False,'Local\\LunaPaper-'+hashlib.sha256(str(key).encode()).hexdigest())
    try:
        r=win32event.WaitForSingleObject(m,win32event.INFINITE if wait else 0)
        if r==win32event.WAIT_TIMEOUT:raise SystemExit('DETAIL 同一论文正在另一个进程中处理。')
        try:yield
        finally:win32event.ReleaseMutex(m)
    finally:m.Close()
def claim(key):
    import atexit
    cm=mutex(key,False)
    cm.__enter__()
    atexit.register(cm.__exit__,None,None,None)
def write(path,text):
    temp=path.with_name(path.name+'.part')
    temp.write_text(text,encoding='utf8')
    temp.replace(path)
def publish(src,out):
    temp=out.with_suffix('.pdf.part')
    shutil.copyfile(src,temp);temp.replace(out)
