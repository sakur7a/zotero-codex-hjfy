import os
from pathlib import Path
import shutil, sys, re

root = Path(os.getenv("HJFY_DATA", Path(__file__).resolve().parent))
paper = Path(os.getenv("HJFY_JOB", root / "work")) / "paper"
dest = Path(os.getenv("HJFY_JOB", root / "work")) / "zh"
from jobfiles import write

if not dest.exists():
    import tempfile

    stage = Path(tempfile.mkdtemp(dir=dest.parent))
    shutil.copytree(
        paper,
        stage,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("main.*~", "*.log", "*.aux", "main.pdf", "*.out"),
    )
    stage.replace(dest)
from texentry import sources
from compat import labels_only
from references import only_refs
from tex_segments import extract, restore, hints, macro_names
from paper_context import tex_roles
from paper_translation import translate_blocks

main = paper / os.getenv("HJFY_ENTRY", "main.tex")
files = sorted(sources(main.parent, main), key=lambda f: (f != main, "abstract" not in f.stem.lower()))
names = macro_names(f.read_text("utf8") for f in files)
plans = {}
meanings = {}
roles = {}
items = {}
for f in files:
    original = f.read_text("utf8")
    pieces = (
        [original] if labels_only(original) or only_refs(original) else extract(original, localize=True)
    )
    role_stream = tex_roles(pieces)
    plan = []
    for piece in pieces:
        if isinstance(piece, str):
            plan.append(piece)
        else:
            key = str(len(items) + 1)
            items[key] = piece[0]
            meanings[key] = hints(piece, names)
            roles[key] = next(role_stream)
            plan.append((key, piece))
    plans[f] = plan
# Follow literal include order for shared terminology across sections.
ordered = {}
seen = set()


def visit(file):
    if file in seen or file not in plans:
        return
    seen.add(file)
    for part in plans[file]:
        if isinstance(part, str):
            include = re.fullmatch(r"\\(?:input|include)\s*\{([^{}]+)\}", part)
            if include:
                child = Path(include[1].strip())
                if not child.suffix:
                    child = child.with_suffix(".tex")
                visit(main.parent / child)
        else:
            ordered[part[0]] = items[part[0]]


for file in files:
    visit(file)
items = ordered
try:
    translated = translate_blocks(
        items,
        "tex",
        os.getenv("HJFY_MODEL", "gpt-6-luna"),
        dest.parent / "batches",
        progress=lambda i, n: print(f"FILE {i}/{n} 正文批次", flush=True),
        meanings=meanings,
        roles=roles,
    )
    for f, plan in plans.items():
        result = "".join(v if isinstance(v, str) else restore(v[1], translated[v[0]]) for v in plan)
        write(dest / f.relative_to(paper), result)
except (RuntimeError, ValueError) as exc:
    sys.exit("DETAIL " + str(exc))
