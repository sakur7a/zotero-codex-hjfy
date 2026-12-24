"""Send only validated arXiv output filenames to the local Zotero extension."""
import json
import os
from pathlib import Path
import re
import time
import uuid
from translation_library import LIBRARY
from jobfiles import write, mutex

def archive_arxiv(ident, translated, progress=lambda text: None):
    home=Path(os.environ['LOCALAPPDATA'])/'LunaPaper'
    pdf=Path(translated).resolve(strict=True)
    if (not re.fullmatch(r'[0-9]{4}\.[0-9]{4,5}(?:v[1-9][0-9]*)?',ident)
        or pdf.parent not in ((home/'data/outputs').resolve(),(LIBRARY/'arXiv'/ident.split('v')[0]).resolve())
        or not re.fullmatch(re.escape(ident)+r'(?:-[a-zA-Z0-9_.-]+)?-zh\.pdf',pdf.name)):
        raise ValueError('译文文件名或目录与 arXiv 编号不匹配')
    with pdf.open('rb') as f:
        if f.read(5)!=b'%PDF-':
            raise ValueError('译文 PDF 无效')
    with mutex('codex-hjfy-desktop-import'):
        inbox=home/'zotero-inbox'
        inbox.mkdir(exist_ok=True,parents=True)
        token=uuid.uuid4().hex
        request=inbox/(token+'.request')
        reply=inbox/(token+'.reply')
        write(request,json.dumps(dict(id=ident,name=pdf.name,created=int(time.time()*1000))))
        start=time.monotonic()
        last=''
        try:
            while True:
                if reply.exists():
                    msg=json.loads(reply.read_text('utf8'))
                    if 'error' in msg:
                        raise RuntimeError(msg['error'])
                    if 'key' in msg:
                        return msg['key']
                    if msg.get('status') and last!=msg['status']:
                        last=msg['status']
                        progress(last)
                elapsed=time.monotonic()-start
                if elapsed>12 and request.exists():
                    raise TimeoutError('请打开 Zotero 并启用 Codex HJFY 1.2，再点「添加到 Zotero」')
                if elapsed>660:
                    raise TimeoutError('归档超时，请检查 Zotero 后重试')
                time.sleep(.35)
        finally:
            request.unlink(missing_ok=True)
            reply.unlink(missing_ok=True)
