"""Model discovery and translation use the same local Codex installation."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import threading


def executable():
    if os.getenv("HJFY_CODEX"):
        return os.environ["HJFY_CODEX"]
    try:
        location = sp.check_output(
            ["powershell.exe", "-NoProfile", "-Command",
             "(Get-AppxPackage OpenAI.Codex).InstallLocation"],
            text=True, timeout=8, creationflags=sp.CREATE_NO_WINDOW).strip()
        cli = Path(location) / "app/resources/codex.exe"
        if location and cli.is_file():
            return str(cli)
    except (OSError, sp.SubprocessError):
        pass
    cli = shutil.which("codex.exe") or shutil.which("codex.cmd")
    if not cli:
        raise FileNotFoundError("找不到 Codex，请安装 Codex 或设置 HJFY_CODEX")
    return cli


def native_models():
    with sp.Popen([executable(), "app-server"], stdin=sp.PIPE, stdout=sp.PIPE,
                  stderr=sp.DEVNULL, text=True, encoding="utf8",
                  creationflags=sp.CREATE_NO_WINDOW) as proc:
        timer = threading.Timer(15, proc.kill)
        timer.start()
        try:
            def send(**message):
                proc.stdin.write(json.dumps(message) + "\n")
                proc.stdin.flush()
            send(id=1, method="initialize", params={"clientInfo": {
                "name": "codex_hjfy", "version": "1.7.0"}})
            choices = []
            for line in proc.stdout:
                response = json.loads(line)
                if "error" in response:
                    break
                if response.get("id") == 1:
                    send(method="initialized")
                    send(id=2, method="model/list", params={"limit": 100})
                elif response.get("id") == 2:
                    result = response["result"]
                    for model in result["data"]:
                        name = model["id"]
                        levels = model.get("supportedReasoningEfforts") or []
                        if not model.get("hidden") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) and (
                                not levels or any(l.get("reasoningEffort") == "low" for l in levels)):
                            choices.append(name)
                    if not result.get("nextCursor"):
                        return list(dict.fromkeys(choices))
                    send(id=2, method="model/list", params={"cursor": result["nextCursor"]})
            return []
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=2)
            except sp.TimeoutExpired:
                proc.kill()
            timer.cancel()
