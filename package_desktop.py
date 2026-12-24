"""Build a local launcher bound to the current Windows Python installation."""

from pathlib import Path
import sys, zipfile, io
import struct
import win32api
import pip._vendor.distlib as distlib

root = Path(__file__).resolve().parent
launcher = Path(distlib.__file__).parent / "w64.exe"
python = Path(sys.executable).with_name("pythonw.exe")
assert python.is_file()
out = root / "Codex HJFY.exe"
out.write_bytes(launcher.read_bytes())
# Write the Windows shell icon before appending distlib's shebang and zip payload.
icons = {s: (root / f"assets/mark{s}.png").read_bytes() for s in (16, 32, 40, 48, 64, 128)}
handle = win32api.BeginUpdateResource(str(out), False)
try:
    group = struct.pack("<HHH", 0, 1, len(icons))
    for i, (size, image) in enumerate(icons.items(), 1):
        win32api.UpdateResource(handle, 3, i, image, 0)
        group += struct.pack("<BBBBHHIH", size, size, 0, 0, 1, 32, len(image), i)
    win32api.UpdateResource(handle, 14, 1, group, 0)
except Exception:
    win32api.EndUpdateResource(handle, True)
    raise
win32api.EndUpdateResource(handle, False)
payload = io.BytesIO()
with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
    for size, image in icons.items():
        z.writestr(f"assets/mark{size}.png", image)

    for name in ("ai_terms.tsv", "verbatim.tsv", "library.html", "mark.svg"):
        z.write(root / "src" / name, name)
    for f in sorted((root / "src").glob("*.py")):
        z.write(f, f.name)
with out.open("ab") as f:
    f.write(f'#!"{python}"\n'.encode())
    f.write(payload.getvalue())
