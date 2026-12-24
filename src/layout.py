"""Conservative layout adjustments, applied only to the temporary TeX build tree."""

import re

from compat import endgroup
from jobfiles import write

CJK = re.compile("[一-鿿]")
SINGLE_IMAGE = re.compile(
    r"(\\vbox\s+to\s+)(?P<height>(?:\d+(?:\.\d*)?|\.\d+)\s*(?:cm|mm|in|pt|em|ex))"
    r"(?P<before>\s*\{\s*\\vfil\s*\\includegraphics\s*\[)"
    r"(?P<options>[^][\n]+)"
    r"(?P<after>\]\s*\{[^{}%\n]+\}\s*\\vfil\s*\})"
)
TITLE = re.compile(r"(?m)^(?P<start>[ \t]*\\(?:title|icmltitle)\s*\{)(?P<body>[^{}%\n]+)\}")
ADJUSTED = re.compile(
    r"\\begin\{adjustbox\}\s*\{[^}\n]*\bwidth\s*=[^}\n]*\}" r"(?P<content>.*?)\\end\{adjustbox\}", re.S
)
COLS = re.compile(r"\\begin\{tabular\}\s*\{")
BOX = re.compile(r"([pmb])\{(\d*\.\d+|\d+)cm\}")
SCALED_COLUMNS = re.compile(
    r"^([lcr|\s]*?)((?:\s*>\{\\centering\\arraybackslash\}[pm]\{\d*\.?\d+cm\}[|]*)+)\s*$"
)


def fit_box(m):
    opts = m["options"]
    if not re.fullmatch(
        r"(?:\s*(?:width\s*=\s*(?:\d*\.?\d*)\\(?:line|column|text)width|keepaspectratio)\s*,?)+", opts
    ):
        return m[0]
    if "width" not in opts:
        return m[0]
    opts = opts.strip().rstrip(",") + ",height=" + m["height"]
    if "keepaspectratio" not in opts:
        opts += ",keepaspectratio"
    return m[1] + m["height"] + m["before"] + opts + m["after"]


def flow_title(m):
    body = m["body"]
    # Do not remove intentional vertical spacing, title macros, or subtitle separators.
    if (
        not CJK.search(body)
        or body.count(r"\\") != 1
        or "\\" in body.replace(r"\\", "")
        or "[" in body
        or "]" in body
    ):
        return m[0]
    left, right = [s.strip() for s in body.split(r"\\")]
    if left and right and (not CJK.search(left) or not CJK.search(right)):
        return m[0]
    # Let the CJK engine break a short translated title at the natural width.
    if sum(2 if ord(c) > 127 else 1 for c in left + right) > 60:
        return m[0]
    gap = " " if re.search("[A-Za-z0-9]$", left) and re.match("[A-Za-z0-9]", right) else ""
    return m["start"] + left + gap + right + "}"


def fit_columns(m):
    # Width changes are safe only inside a table that will be scaled as a whole.
    body = m[0]
    cols = COLS.search(body)
    if not cols or not CJK.search(body):
        return body
    end = endgroup(body, cols.end() - 1)
    if not end:
        return body

    def widen(match):
        width = float(match[2])
        # A single CJK glyph may be wider than the old fixed-width column.
        if 0 < width < 0.4:
            return match[1] + "{0.4cm}"
        return match[0]

    spec = body[cols.end() : end - 1]
    fixed = SCALED_COLUMNS.fullmatch(spec)
    if fixed:
        # A fixed paragraph column cannot wrap a decimal or a short acronym.
        # Let TeX measure such columns naturally when every body row agrees.
        start = len(re.findall("[lcr]", fixed[1]))
        count = len(BOX.findall(fixed[2]))
        rows = [row.split("&") for row in body[end:].split(r"\\") if "&" in row]
        cells = [v for row in rows[1:] for v in row[start:]]
        if (
            len(rows) >= 3
            and all(len(row) == start + count for row in rows)
            and all(re.fullmatch(r"\s*(?:\\textbf\{)?[+\-]?[\d.,]+(?:\\%)?\}?\s*", v) for v in cells)
            and all(len(v.strip()) < 40 for v in rows[0][start:])
        ):
            spec = fixed[1] + re.sub(
                r">\{\\centering\\arraybackslash\}[pm]\{\d*\.?\d+cm\}", "c", fixed[2]
            )
    adjusted = body[: cols.end()] + BOX.sub(widen, spec) + body[end - 1 :]
    # A fraction of textwidth can exceed the available width in a column.
    return re.sub(
        r"^(\\begin\{adjustbox\}\s*\{width=\d*\.?\d*\\textwidth)\}",
        lambda m: m[1] + r",max width=\linewidth}",
        adjusted,
    )


def fit_layout(text):
    text = TITLE.sub(flow_title, text)
    text = SINGLE_IMAGE.sub(fit_box, text)
    return ADJUSTED.sub(fit_columns, text)


def typeset(files):
    for path in files:
        text = path.read_text("utf8")
        adjusted = fit_layout(text)
        if text != adjusted:
            write(path, adjusted)
