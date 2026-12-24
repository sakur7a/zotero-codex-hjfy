"""Build a local launcher bound to the current Windows Python installation."""

from pathlib import Path
import sys, zipfile, io
import pip._vendor.distlib as distlib

root = Path(__file__).resolve().parent
launcher = Path(distlib.__file__).parent / "w64.exe"
python = Path(sys.executable).with_name("pythonw.exe")
assert python.is_file()
out = root / "Codex HJFY.exe"
out.write_bytes(launcher.read_bytes() + f'#!"{python}"\n'.encode())
payload = io.BytesIO()
with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("ai_terms.tsv", "verbatim.tsv"):
        z.write(root / "src" / name, name)
    for f in sorted((root / "src").glob("*.py")):
        z.write(f, f.name)
with out.open("ab") as f:
    f.write(payload.getvalue())
