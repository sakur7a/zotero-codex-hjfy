"""Check the local runtime without submitting a translation or printing credentials."""
import importlib
import importlib.metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from codex_runtime import executable, native_models


def main():
    failures = []
    def check(label, value):
        if not value:
            failures.append(label)
        print(f"{label}: {value or '未检测到'}")

    check("Windows x64", os.name=="nt" and sys.maxsize>2**32)
    check("Python 3.12", sys.version.split()[0] if sys.version_info[:2]==(3,12) else None)
    check("Python Launcher", next((str(p) for p in (
        Path(os.getenv("SystemRoot",""))/"py.exe",
        Path(os.getenv("LOCALAPPDATA",""))/"Programs/Python/Launcher/py.exe"
    ) if p.is_file()),None))
    for name in ("curl.exe","powershell.exe"):
        check(name,shutil.which(name))
    for mod, package in (("win32event","pywin32"),("pymupdf","PyMuPDF"),
                         ("fontTools","fonttools"),("tkinter",None)):
        try:
            module=importlib.import_module(mod)
            check(mod,importlib.metadata.version(package) if package else module.TkVersion)
        except (ImportError,OSError,importlib.metadata.PackageNotFoundError):
            check(mod,None)
    try:
        cli=executable()
        check("Codex CLI",subprocess.check_output([cli,"--version"],text=True,timeout=10).strip())
        check("Codex 已登录",subprocess.run([cli,"login","status"],capture_output=True,timeout=15).returncode==0)
        check("Low 模型",", ".join(native_models()))
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        check("Codex CLI / model/list",False)
        print(type(exc).__name__)
    print("请在 Zotero 10 的插件管理器确认 Codex HJFY 已启用。此检查不测试下载、编译或模型额度。")
    return int(bool(failures))


if __name__=="__main__":
    sys.exit(main())
