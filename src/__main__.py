from pathlib import Path
import os,sys,runpy
archive=Path(sys.argv[0]).resolve()
base=archive.parent
if base.name=='outputs' and (base.parent/'hjfy.py').exists() and (base.parent/'work').is_dir():
    data=base.parent
else:
    data=Path(os.environ['LOCALAPPDATA'])/'LunaPaper'/'data'
data.mkdir(parents=True,exist_ok=True)
os.environ.update(LUNA_ARCHIVE=str(archive),HJFY_DATA=str(data))
if len(sys.argv)>2 and sys.argv[1]=='--worker' and sys.argv[2] in ('hjfy','translate','build','pdf_translate'):
    name=sys.argv[2];sys.argv=[name,*sys.argv[3:]]
    runpy.run_module(name,run_name='__main__')
else:
    try:runpy.run_module('app',run_name='__main__')
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0,str(exc),'Codex HJFY',16)
