"""Exact conversions for explicitly scaled counts in prose, independent of paper/topic."""

from collections import Counter
from decimal import Decimal, localcontext
import re

POWERS = {"thousand": 3, "million": 6, "billion": 9, "trillion": 12}
CHINESE = (("万亿", 12), ("亿", 8), ("万", 4), ("", 0))
DECIMAL = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
SCALE = r"(?i:thousand|million|billion|trillion)"
SPACE = r"(?:[ \t]+|\r?\n[ \t]*|~|\\[, ])"
# The sign, qualifier, currency and physical unit remain outside the amount.
# Do not interpret compact suffixes such as K, M, B or identifiers as a scale.
SCALED = re.compile(rf"(?<![\w.,/])({DECIMAL}){SPACE}({SCALE})(?![\w-])")
RANGE = re.compile(
    rf"(?<![\w.,/])({DECIMAL})(?:\s*(?:–|--|-)\s*|\s+(?i:to)\s+)({DECIMAL}){SPACE}({SCALE})(?![\w-])"
)
# A shared exponent or an uncertain boundary must not silently rescale one endpoint.
AMBIGUOUS = re.compile(
    rf"(?:{DECIMAL}\s*(?:±|[-–—]|(?i:to|and|or)|\\pm)\s*|\d[eE][+-]?|\d\s*[/×]\s*|[A-Za-z][_-])$"
)
PDF_LITERAL = re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+|\$[^$\n]+\$")


def render(value, scale):
    """Shift the decimal point exactly and keep written precision where representable."""
    raw = value.replace(",", "")
    with localcontext() as ctx:
        ctx.prec = max(28, len(raw) + 3)
        amount = Decimal(raw).scaleb(POWERS[scale.lower()])
        suffix, shift = next((u, n) for u, n in CHINESE if n == 0 or amount >= 10**n)
        number = amount.scaleb(-shift)
        result = format(number, "f")
        if "." not in raw and "." in result:
            result = result.rstrip("0").rstrip(".")
        if Decimal(result).scaleb(shift) != amount:
            raise ValueError("数量换算不等值")
        return result + suffix


def formatted(raw):
    """Render a whole recognized token, preserving literal input otherwise."""
    span = RANGE.fullmatch(raw)
    if span:
        a, b, scale = span.groups()
        return render(a, scale) + "至" + render(b, scale)
    span = SCALED.fullmatch(raw)
    return render(*span.groups()) if span else raw


def match_amount(text, start):
    span = RANGE.match(text, start) or SCALED.match(text, start)
    if not span or AMBIGUOUS.search(text[max(0, start - 65) : start]):
        return None
    # A ratio, model version, or a number in a dash-separated date is not a count.
    if re.search(r"\d(?:--?|[–:/])$", text[max(0, start - 4) : start]):
        return None
    return span


def pdf_quantities(text):
    """Use the same locale for text extracted from PDFs as for TeX prose."""
    out = []
    pos = 0
    for m in re.finditer(PDF_LITERAL.pattern + r"|\d[\d,.]*", text):
        if m.start() < pos or not m[0][0].isdigit() or "@" in m[0]:
            continue
        hit = match_amount(text, m.start())
        if hit:
            out.extend((text[pos : hit.start()], formatted(hit[0])))
            pos = hit.end()
    return "".join(out) + text[pos:]


# Compare numeric *values*, so a grouped integer or a Chinese scale need not
# use the same number of glyphs. Separate percent from percentage points.
NUMBER = re.compile(
    rf"(?<!\d)({DECIMAL})(?:\s*({SCALE}\b|万亿|亿|万|千|百万|十亿))?"
    r"(?:\s*(%|％|percent(?:age)?\s+points?\b|percent\b|个百分点))?",
    re.I,
)
MULTIPLIER = dict(POWERS, **dict(CHINESE), 千=3, 百万=6, 十亿=9)


def signature(text):
    result = Counter()
    for m in NUMBER.finditer(text):
        n, scale, unit = m.groups()
        scale = (scale or "").lower()
        with localcontext() as ctx:
            ctx.prec = max(28, len(n) + 3)
            value = Decimal(n.replace(",", "")).scaleb(MULTIPLIER[scale])
        if unit:
            unit = "pp" if "point" in unit.lower() or "点" in unit else "%"
        # Distinguish unary minus from a numerical range, including scientific notation.
        before = text[max(0, m.start() - 12) : m.start()].rstrip()
        if before.endswith(("-", "−")) and not before[:-1].rstrip()[-1:].isdigit():
            value = value.copy_negate()
        result[(value, unit)] += 1
    return result


# One inline formatting wrapper can be retained around a whole count. It stays
# opaque to the model; an exact number embedded in math/metadata is never edited.
STYLED = re.compile(r"(\\(?:textbf|textit|textnormal|textsf|textrm|emph)\s*\{)([^{}]+)(\})")
NUMERIC = re.compile(rf"{DECIMAL}(?:\\%)?")


def number_span(value):
    match = STYLED.fullmatch(value)
    body = match[2] if match else value
    return bool(NUMERIC.fullmatch(body) or SCALED.fullmatch(body) or RANGE.fullmatch(body))


def localized_token(token):
    style = STYLED.fullmatch(token)
    if style:
        return style[1] + formatted(style[2]) + style[3]
    return formatted(token)


def displayed_quantity(value):
    style = STYLED.fullmatch(value)
    body = style[2] if style else value
    if re.fullmatch(rf"{DECIMAL}(?:万亿|亿|万)?(?:至{DECIMAL}(?:万亿|亿|万)?)?", body):
        return body
    return None
