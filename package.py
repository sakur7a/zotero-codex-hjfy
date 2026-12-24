from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from io import BytesIO
import json
root=Path(__file__).resolve().parent
engine=BytesIO()
with ZipFile(engine,'w',ZIP_DEFLATED) as z:
    for f in sorted((root/'src').glob('*.py')):
        if f.stem not in ('app','paperqueue','zotero_local','zotero_bridge'):
            z.write(f,f.name)
with ZipFile(root/'codex-hjfy.xpi','w',ZIP_DEFLATED) as z:
    for name in ('manifest.json','bootstrap.js','worker.py','preferences.xhtml','preferences.js'):
        z.write(root/'addon'/name,name)
    z.writestr('engine.b64',__import__('base64').b64encode(engine.getvalue()))
