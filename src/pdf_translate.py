from pathlib import Path
import time
started = time.monotonic()
import pymupdf as fitz, re, sys, os, json, subprocess as sp, hashlib
from jobfiles import claim, write

root = Path(os.getenv("HJFY_DATA", Path(__file__).resolve().parent))
if len(sys.argv) < 2:
    sys.exit("DETAIL 请指定待翻译的 PDF")
source = sys.argv[1]
if source.startswith("https://"):
    if re.fullmatch(r"https://aclanthology.org/[\w.-]+/?", source) and not source.endswith(".pdf"):
        source = source.rstrip("/") + ".pdf"
    path = root / "work" / (hashlib.sha256(source.encode()).hexdigest()[:14] + ".pdf")
    path.parent.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        temp = path.with_suffix(".download")
        sp.run(["curl.exe", "-fLsS", "--retry", "2", source, "-o", str(temp)], check=True)
        temp.replace(path)
else:
    path = Path(source)
doc = fitz.open(path)
from pdf_segments import extract_pdf

with path.open("rb") as f:
    digest = hashlib.file_digest(f, "sha256").hexdigest()
job = root / "work" / digest[:12]
claim("pdf:" + job.name)
job.mkdir(parents=True, exist_ok=True)
rows = dict(extract_pdf(doc))
if __name__ == "__main__" and "--inspect" in sys.argv:
    for key, r in rows.items():
        print(key, round(r["size"]), r["en"][:28], r["en"][-15:])
    sys.exit()
model = os.getenv("HJFY_MODEL", "gpt-6-luna")


def translate():
    from paper_translation import translate_blocks

    blocks = {key: r["en"] for key, r in rows.items()}
    roles = {key: r["role"] for key, r in rows.items()}
    try:
        return translate_blocks(
            blocks,
            "pdf",
            model,
            job / "batches",
            progress=lambda i, n: print(f"PDF {i}/{n}", flush=True),
            roles=roles,
        )
    except (RuntimeError, ValueError) as exc:
        sys.exit("DETAIL " + str(exc))


if not rows:
    sys.exit("DETAIL 未找到可翻译文本，扫描件请先做 OCR。")
write(job / "source.json", json.dumps(rows, ensure_ascii=False, indent=1))
if "--build" in sys.argv:
    zh = json.loads((job / "translated.json").read_text("utf8"))
    if set(zh) != set(rows):
        raise ValueError("文本块与缓存不匹配")
else:
    zh = translate()
write(job / "translated.json", json.dumps(zh, ensure_ascii=False, indent=1))
if (job / "edits.json").exists():
    zh.update(json.loads((job / "edits.json").read_text("utf8")))
fonts = Path(os.getenv("HJFY_FONTS", Path(os.environ["LOCALAPPDATA"]) / "Microsoft/Windows/Fonts"))


def font(weight):
    path = fonts / ("SourceHanSerifCN-" + weight + ".otf")
    if not path.exists():
        return fitz.Font("china-s")
    from fontTools.ttLib import TTFont
    from fontTools import subset
    import io

    f = TTFont(path, recalcBBoxes=False)
    sub = subset.Subsetter()
    sub.populate(text="".join(zh.values()) + " ")
    sub.subset(f)
    if "CFF " in f:
        top = f["CFF "].cff.topDictIndex[0]
        if hasattr(top, "ROS"):
            top.ROS = ("Adobe", "Identity", 0)
            top.CIDCount = len(top.charset)
            top.charset[:] = [".notdef"] + ["cid%05d" % i for i in range(1, len(top.charset))]
            top.CharStrings.charStrings = dict(zip(top.charset, range(len(top.charset))))
    buf = io.BytesIO()
    f.save(buf)
    return fitz.Font(fontbuffer=buf.getvalue())


regular, bold = font("Regular"), font("Bold")
fitz.TOOLS.set_small_glyph_heights(True)


def wrap(txt, font, w):
    lines = []
    line = ""
    length = 0
    for token in re.findall(
        r"[“（【《(\[]*(?:[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)*|.)[，。！？；、：”）】〕」》,.;:)\]%]*", txt
    ):
        if length + font.text_length(token, fontsize=1) > w and line:
            if line.strip():
                lines.append(line.rstrip())
            line = ""
            length = 0
        if not line and token.isspace():
            continue
        line += token
        length += font.text_length(token, fontsize=1)
    if line:
        lines.append(line.rstrip())
    return lines


sizes = {}
for n, page in enumerate(doc, 1):
    items = {k: r for k, r in rows.items() if k.startswith(str(n) + ".")}
    if not items:
        continue
    for k, r in items.items():
        for line in r["lines"]:
            page.add_redact_annot(fitz.Rect(line) + (0, 2, 0, -2), fill=False, cross_out=False)
    page.apply_redactions(images=0, graphics=0)
    writer = fitz.TextWriter(page.rect)
    for k, r in items.items():
        box = fitz.Rect(r["box"])
        centered = r["centered"]
        ishead = r["bold"]
        face = bold if ishead else regular
        size = min(16 if ishead else 11.5, r["size"] * (1.08 if ishead else 1.045))
        txt = zh[k].strip().replace("\n", " ")
        while size > 5:
            lines = wrap(txt, face, box.width / size)
            if size * (1 + 1.23 * (len(lines) - 1)) <= box.height + 0.5 and all(
                face.text_length(l, fontsize=size) <= box.width + 0.1 for l in lines
            ):
                break
            size -= 0.15
        else:
            raise ValueError((k, txt))
        lead = min(size * 1.58, (box.height - size) / max(1, len(lines) - 1))
        y = box.y0 + size * 0.86
        if len(lines) == 1:
            y += min(4, (box.height - size) * 0.43)
        for i, line in enumerate(lines):
            extra = box.width - face.text_length(line, fontsize=size)
            x = box.x0 + (extra / 2 if centered else 0)
            if i + 1 < len(lines) and not centered and 0 < extra < 2.4 * size and len(line) > 3:
                parts = re.findall(r"[a-zA-Z0-9.-]+|.", line)
                for a in parts:
                    writer.append((x, y), a, font=face, fontsize=size)
                    x += face.text_length(a, fontsize=size) + extra / max(1, len(parts) - 1)
            else:
                writer.append((x, y), line, font=face, fontsize=size)
            y += lead
        sizes[k] = round(size, 2)
    writer.write_text(page)
from translation_library import destination, refresh_index

target = destination(
    (path.stem + "-" + job.name[:6]) + ("" if model == "gpt-6-luna" else "-" + model) + "-zh.pdf",
    arxiv=False,
)

print("RENDER", flush=True)
stage = target.with_suffix(".part.pdf")
doc.save(stage, garbage=3, deflate=True)
stage.replace(target)
refresh_index()
if "--build" not in sys.argv:
    from translation_usage import built
    built(job / "batches", started)
print("RESULT", target, flush=True)
