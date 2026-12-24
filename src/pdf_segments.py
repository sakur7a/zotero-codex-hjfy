"""Find editable prose boxes using page geometry, not document IDs or page numbers."""

from collections import Counter
import re
import unicodedata
import pymupdf as fitz

from references import heading

CAPTION = re.compile(r"^(?:fig(?:ure)?\.?|table|algorithm)\s*(?:[A-Z]?\d+|[IVX]+)\b", re.I)
SECTION = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z]|[IVX]+)\s+[A-Z]")
HEADING = re.compile(
    r"^(?:abstract|introduction|discussion|conclusions?|results|methods?|limitations|related work|acknowledg[e]?ments?)\.?$",
    re.I,
)
HYPHENATED = re.compile(r"(?<=[a-z])-\n(?=[a-z])")


def line_text(line):
    parts = []
    raised = False
    for span in line["spans"]:
        value = span["text"]
        # Extraction normally flattens superscripts. Keep numeric exponents
        # unambiguous when a paper gives a learning rate or a power of ten.
        if span["flags"] & 1 and re.fullmatch(r"[−+\-0-9]+", value):
            if not raised and parts and re.search(r"\d$", parts[-1]):
                parts.append("^")
                raised = True
        else:
            raised = False
        parts.append(value)
    return "".join(parts)


def typical(blocks):
    counts = Counter()
    for block in blocks:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["size"] >= 7.5 and sum(c.isalpha() for c in span["text"]) >= 8:
                    counts[round(span["size"] * 2) / 2] += len(span["text"])
    return counts.most_common(1)[0][0] if counts else 10


def compose(lines):
    raw = "\n".join(line_text(line).strip() for line in lines)
    # Preserve the hyphen in technical compounds when rejoining column wraps.
    raw = re.sub(
        r"(?i)\b(fine|pre|post|self|few|zero|multi|large|low|high|cross|non|end|to|state|text|image|in|out|of|the|real|task|token|vision|language|ground|open|closed)-\n",
        r"\1-",
        raw,
    )
    return " ".join(unicodedata.normalize("NFKC", HYPHENATED.sub("", raw)).split())


def label(line):
    main = max(line["spans"], key=lambda x: len(x["text"].strip()))
    size = max(s["size"] for s in line["spans"])
    bold = bool(main["flags"] & 16) or "bold" in main["font"].lower()
    return size, bold


def runs(blocks, body):
    """Split caption/prose/section collisions, avoid independent table cells."""
    for block in blocks:
        current = []
        for line in block.get("lines", []):
            if not line["spans"] or not line_text(line).strip():
                continue
            size, bold = label(line)
            if line["dir"] != (1.0, 0.0) or size < max(6.5, min(8, body * 0.72)):
                if current:
                    yield current
                    current = []
                continue
            if current:
                prev = current[-1]
                _, y0, x1, y1 = prev["bbox"]
                x, y, xend, _ = line["bbox"]
                first_size, first_bold = label(current[0])
                same_row = abs(y - y0) < size * 0.32
                far_apart = same_row and x - x1 > size * 2.1
                different_column = (
                    xend < current[0]["bbox"][0] - size or x > current[0]["bbox"][2] + size * 2
                )
                style_change = not same_row and (
                    abs(size - first_size) > max(0.7, 0.065 * first_size)
                    or (
                        first_bold
                        and not bold
                        and len(current) <= 2
                        and (HEADING.match(compose(current)) or SECTION.match(compose(current)))
                    )
                )
                if (
                    far_apart
                    or different_column
                    or y < y0 - size * 0.55
                    or y - y1 > size
                    or style_change
                ):
                    yield current
                    current = []
            current.append(line)
        if current:
            yield current


def box_for(lines):
    rect = fitz.Rect()
    for line in lines:
        rect |= fitz.Rect(line["bbox"])
    return rect


def is_centered(box, width):
    return abs((box.x0 + box.x1) - width) < width * 0.08


def merge_runs(groups, page_width, body, first_page):
    """Rejoin line fragments, only when baselines and column edges agree."""
    previous = None
    for lines in groups:
        if previous:
            a, b = box_for(previous), box_for(lines)
            size, bold = label(previous[0])
            size2, bold2 = label(lines[0])
            gap = b.y0 - a.y1
            nearby = -0.45 * size < gap < 0.42 * size and abs(size2 - size) < 0.45
            title = (
                first_page
                and size >= body + 1.2
                and is_centered(a, page_width)
                and is_centered(b, page_width)
                and not re.search(r"[@,]", compose(previous))
            )
            continuation = (
                abs(a.x0 - b.x0) < size * 1.6
                and len(previous) <= 2
                and a.width >= b.width * 0.65
                and a.width <= b.width * 1.15
                and len(compose(previous)) >= 20
                and bold == bold2
                and not re.search(r"[.;:?!]$", compose(previous))
                and not CAPTION.match(compose(lines))
            )
            if nearby and (title or continuation):
                previous.extend(lines)
                continue
            yield previous
        previous = list(lines)
    if previous:
        yield previous


def extract_pdf(doc):
    inside_refs = False
    for n, page in enumerate(doc, 1):
        blocks = page.get_text("dict", flags=0)["blocks"]
        body = typical(blocks)
        layout = list(merge_runs(runs(blocks, body), page.rect.width, body, n == 1))
        abstract_y = next(
            (box_for(x).y0 for x in layout if re.fullmatch(r"abstract[:.]?", compose(x), re.I)), None
        )
        starts = Counter(
            round(line["bbox"][1])
            for b in blocks
            for line in b.get("lines", [])
            if line["spans"] and label(line)[0] >= body * 0.65
        )
        seen_title = False
        for j, lines in enumerate(layout):
            box = box_for(lines)
            text = compose(lines)
            marker = heading(text) or heading(line_text(lines[0]))
            if marker == "refs":
                inside_refs = True
                if len(text) > 36:
                    continue
            elif marker == "resume":
                inside_refs = False
            elif inside_refs:
                continue
            if not re.search("[a-zA-Z]{3}", text):
                continue
            size, bold = label(lines[0])
            if (
                box.height < 6
                or box.width < 26
                or box.y1 > page.rect.height * 0.94
                or box.y0 < page.rect.height * 0.025
            ):
                continue
            if text.startswith(("http://", "https://", "arXiv:")) or "@" in text or "©" in text:
                continue
            title = (
                not seen_title
                and n == 1
                and size > body + 1.0
                and box.y0 < page.rect.height * 0.35
                and len(text) > 12
                and not HEADING.match(text)
                and not CAPTION.match(text)
                and not (abstract_y and box.y0 >= abstract_y)
            )
            if (
                n == 1
                and abstract_y
                and box.y0 < abstract_y
                and not title
                and (seen_title or is_centered(box, page.rect.width))
                and not CAPTION.match(text)
            ):
                continue
            if title:
                seen_title = True
            caption = bool(CAPTION.match(text))
            heading_row = bool(
                marker
                or HEADING.match(text)
                or (SECTION.match(text) and len(text) < 105 and len(lines) <= 3)
            )
            if not title and not caption and box.height < size * 2.1:
                top = round(box.y0)
                crowded = sum(starts[t] for t in range(top - 2, top + 3)) >= 4
                if (
                    crowded
                    or (len(text) < 15 and size < body * 0.92 and not marker)
                    or (
                        len(lines) > 1
                        and all(abs(line["bbox"][1] - box.y0) < size * 0.3 for line in lines)
                        and not SECTION.match(text)
                        and re.search(r"\b(?:19|20)\d{2}\b", text)
                    )
                ):
                    continue
            if (
                not title
                and not heading_row
                and not caption
                and (
                    box.width < 55 or len(text) < 38 or len(re.findall(r"\d", text)) > len(text) * 0.16
                )
            ):
                continue
            # Leave tables, diagram labels and non-prose math rows in the original.
            if (
                not caption
                and not heading_row
                and (
                    sum(
                        abs(left["bbox"][1] - right["bbox"][1]) < size * 0.28
                        for left, right in zip(lines, lines[1:])
                    )
                    > max(1, len(lines) // 3)
                )
            ):
                continue
            role = "title" if title else "caption" if caption else "heading" if heading_row else "prose"
            yield f"{n}.{j}", dict(
                box=list(box),
                en=text,
                bold=title or heading_row or (bold and box.height < 32),
                size=size,
                centered=(title or heading_row) and is_centered(box, page.rect.width),
                role=role,
                lines=[list(line["bbox"]) for line in lines],
            )
