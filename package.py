from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from io import BytesIO
import base64

root = Path(__file__).resolve().parent
engine = BytesIO()
with ZipFile(engine, "w", ZIP_DEFLATED) as z:

    for name in ("ai_terms.tsv", "verbatim.tsv", "library.html", "mark.svg"):
        z.write(root / "src" / name, name)
    for f in sorted((root / "src").glob("*.py")):
        if f.stem not in ("app", "desktop_ui", "paperqueue", "zotero_local", "zotero_bridge"):
            z.write(f, f.name)
with ZipFile(root / "codex-hjfy.xpi", "w", ZIP_DEFLATED) as z:
    for name in ("manifest.json", "bootstrap.js", "worker.py", "preferences.xhtml", "preferences.js"):
        z.write(root / "addon" / name, name)
    z.writestr("engine.b64", base64.b64encode(engine.getvalue()))
    z.write(root / "assets/mark128.png", "mark.png")
