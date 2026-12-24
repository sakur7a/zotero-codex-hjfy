"""Local per-run measurements. Never persist model messages or paper text here."""

import json
import math
import os
import time
from pathlib import Path

from jobfiles import write

FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")
STAGES = {"brief": "术语", "body": "正文", "repair": "补译", "review": "校对"}


def events(stdout):
    rows = []
    for line in (stdout or b"").splitlines():
        try:
            data = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get("type") in ("turn.completed", "turn.failed"):
            rows.append(data.get("usage"))
    return totals(rows or [None])


def totals(rows):
    out = {}
    for field in FIELDS:
        values = [r.get(field) if isinstance(r, dict) else None for r in rows]
        out[field] = sum(values) if all(type(v) is int and v >= 0 for v in values) else None
    inp, cached, generated, _ = (out[k] for k in FIELDS)
    if inp is not None and cached is not None and cached > inp:
        cached = out["cached_input_tokens"] = None
    total = inp + generated if None not in (inp, generated) else None
    out["total_tokens"] = total
    out["uncached_plus_output"] = total - cached if None not in (total, cached) else None
    return out


def estimate(items, meanings, batches, full, editor):
    """Approximate cold-run traffic, including CLI context. Never used to cap output."""
    calls = batches + 2 * int(full)
    chars = sum(map(len, items.values()))
    markers = sum(len(row) for row in meanings.values())
    content = 0.54 * chars + 5 * len(items) + 10 * markers
    minimum, maximum = (5000, 9500) if editor else (8500, 13000)
    low = math.floor((content * 0.75 + calls * minimum) / 1000)
    high = math.ceil((content * 1.4 + calls * maximum) / 1000)
    return f"全新翻译预计 {low:,}k–{high:,}k token（含缓存输入，不含额外补译）"


def describe(doc):
    records = doc["requests"]
    stats = totals(records)
    doc["usage"] = stats
    doc["calls"] = len(records)
    doc["retries"] = sum(r["retry"] for r in records)
    doc["model_seconds"] = round(sum(r["seconds"] for r in records), 3)
    doc["unreported"] = sum(r["total_tokens"] is None for r in records)

    def count(n):
        return f"{n:,}" if n is not None else "未返回"

    total = stats["total_tokens"]
    net = stats["uncached_plus_output"]
    if not records and doc["status"] == "running":
        doc["summary"] = doc.get("estimate", "准备翻译")
    elif total is None:
        doc["summary"] = f"用量不完整 · {doc['unreported']}/{len(records)} 次缺少统计"
    elif net is None:
        doc["summary"] = f"{count(total)} token · 缓存用量未返回"
    else:
        doc["summary"] = f"{count(total)} token · 扣除缓存后 {count(net)}"
    if "wall_seconds" in doc:
        doc["summary"] += f" · {doc['wall_seconds']:.1f} 秒"
    lines = [
        f"{doc['model']} · Low",
        doc.get("estimate", "") if doc["summary"] != doc.get("estimate") else "",
        doc["summary"],
        f"输入 {count(stats['input_tokens'])}，其中缓存 {count(stats['cached_input_tokens'])}",
        f"输出 {count(stats['output_tokens'])}，其中推理 {count(stats['reasoning_output_tokens'])}",
        f"调用 {len(records)} 次，含补译或重试 {doc['retries']} 次 · 模型调用共 {doc['model_seconds']:.1f} 秒",
        f"本地复用 {doc['cache_hits']} 个请求、{doc['row_hits']} 个正文块",
    ]
    for stage, label in STAGES.items():
        subset = [r for r in records if r["stage"] == stage]
        if subset:
            seconds = sum(r["seconds"] for r in subset)
            lines.append(
                f"{label} × {len(subset)}　{count(totals(subset)['total_tokens'])} token　{seconds:.1f} 秒"
            )
    lines.append(
        "总量为输入加输出。缓存和推理均为其中的子项，不重复相加。扣除缓存后的数值不等于计费额度。"
    )
    doc["details"] = "\n".join(filter(None, lines))


def save(folder, doc):
    describe(doc)
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    paths = {Path(folder) / "usage.json"}
    if os.getenv("HJFY_USAGE_PATH"):
        paths.add(Path(os.environ["HJFY_USAGE_PATH"]))
    for path in paths:
        try:
            write(path, text)
        except OSError:
            # A temporarily locked progress file must never invalidate a good translation.
            print("WARN 无法写入本次用量记录 " + str(path), flush=True)


class Usage:
    def __init__(self, folder, model, fresh):
        self.folder = folder
        self.doc = dict(
            model=model,
            fresh=fresh,
            requests=[],
            status="running",
            started=time.monotonic(),
            cache_hits=0,
            row_hits=0,
        )

    def start(self, items, meanings, batches, full, editor):
        self.doc["editor"] = editor
        self.doc["estimate"] = estimate(items, meanings, batches, full, editor)
        save(self.folder, self.doc)
        print("ESTIMATE", self.doc["estimate"], flush=True)

    def record(self, stage, retry, started, proc):
        counters = events(getattr(proc, "stdout", None))
        self.doc["requests"].append(
            dict(
                stage=stage,
                retry=retry,
                seconds=round(time.monotonic() - started, 3),
                exit=getattr(proc, "returncode", None),
                **counters,
            )
        )
        save(self.folder, self.doc)

    def finish(self, status):
        self.doc["status"] = status
        save(self.folder, self.doc)
        print("USAGE", self.doc["summary"], flush=True)


def built(folder, started):
    """Add wall time only after a new PDF was successfully published."""
    try:
        doc = json.loads((Path(folder) / "usage.json").read_text("utf8"))
    except (OSError, ValueError):
        return
    if (
        not isinstance(doc, dict)
        or doc.get("status") != "translated"
        or not isinstance(doc.get("started"), (int, float))
        or doc["started"] < started
    ):
        return
    doc.update(wall_seconds=round(time.monotonic() - started, 3), status="complete")
    save(folder, doc)
    print("USAGE", doc["summary"], flush=True)
