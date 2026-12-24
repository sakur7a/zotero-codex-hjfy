"""Copy method names and selected jargon exactly, without freezing surrounding prose."""

from collections import Counter
from functools import lru_cache
import re

from ai_terminology import IDENTIFIER, read_resource, matches
from tex_segments import TOKEN

VERBATIM = re.compile(r"\[\[V\d+\]\]")
WORD = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:[-./][A-Za-z0-9]+)*(?![A-Za-z0-9_])")
CAPS = re.compile(r"(?:[A-Z][A-Za-z0-9]*|[a-z]{1,3}[A-Z][A-Za-z0-9]*)(?:[-./][A-Za-z0-9]+)*")
DECLARED = re.compile(
    r"(?i:\b(?:we\s+(?:introduce|present|propose|develop|call)|(?:method|model|system|benchmark|dataset)"
    r"\s+(?:called|named|dubbed)|refer to (?:this|it) as|named|dubbed))\s+"
    r"(?:[“‘\"']|[\x60]{1,2})?([A-Z][A-Za-z0-9./-]*(?:\s+[A-Z][A-Za-z0-9./-]*){0,4})"
)
COMMON = set(
    "The And Our This That We These Both For From Based Training Results A An Method Model Models Approach Framework Dataset Network Algorithm Introduction Experiments Main Table Figure Fig Test Discussion Appendix Abstract Image Images Abstracts Data Related Work Conclusion Limitations Pretraining Learning Evaluation Comparison Text Ablation Analysis Performance In With Section Example".split()
)
# Avoid interpreting code/security and software uses as AI jargon just because
# a different sentence mentions AI.
NON_AI = {
    "term": re.compile(
        r"\b(?:access|session|authentication|auth|bearer|api|refresh|oauth|security|csrf)\s+tokens?\b",
        re.I,
    ),
    "patch": re.compile(
        r"\b(?:bug|software|security|kernel|code|source|vulnerability|hotfix|firmware|OS|compiler)\b",
        re.I,
    ),
    "prompt": re.compile(
        r"\b(?:prompt(?:s)?\s+(?:us|them|researchers|people|a|an|the user) (?:to |response|action)|prompt\s+(?:response|delivery|medical|treatment|attention|action)|prompted by|command prompt|prompt payment)\b",
        re.I,
    ),
    "embedding": re.compile(
        r"\b(?:by|after|before|while|when|for)\s+embedding\s+(?:the |a |an |[a-z]+ into)", re.I
    ),
}


def _term_pattern(term):
    return re.escape(term).replace(r"\ ", r"\s+")


@lru_cache(maxsize=1)
def _rules():
    rules = []
    for line in read_resource("verbatim.tsv").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        kind, variants, *target = line.split("\t")
        for term in variants.split(";"):
            # Case-sensitive acronyms: CLIP is a model, clip can be a verb.
            case = (
                0
                if kind == "method"
                and term.lower()
                not in {
                    "softmax",
                    "dropout",
                    "transformer",
                    "transformers",
                    "k-means",
                    "kv cache",
                    "kv-cache",
                }
                else re.I
            )
            rx = re.compile(r"(?<![A-Za-z0-9_])" + _term_pattern(term) + r"(?![A-Za-z0-9_])", case)
            rules.append((kind, rx, target[0] if target else None))
    return rules


def _ordinary_use(kind, m, text):
    if kind not in NON_AI:
        return False
    start = m.start()
    left = max([text.rfind(c, 0, start) for c in ".!?;\n"] + [start - 66]) + 1
    right = start + 76
    for c in ".!?;\n":
        cut = text.find(c, m.end(), right)
        if cut != -1:
            right = cut
    context = text[left:right]
    if kind == "patch":
        before = text[left:start]
        if re.search(
            r"(?:image|visual|video|non-overlapping|input|pixel|masked|square|flattened)\s+$",
            before,
            re.I,
        ):
            return False
    if kind == "term":
        return any(r.start() <= start - left < r.end() for r in NON_AI[kind].finditer(context))
    return bool(NON_AI[kind].search(context))


def _is_name(name):
    parts = name.split()
    if (
        not 1 <= len(parts) <= 6
        or len(name) > 70
        or parts[0] in {"We", "The", "An", "This", "Our", "A"}
    ):
        return False
    if not all(CAPS.fullmatch(p) for p in parts):
        return False
    return not all(part in COMMON or len(part) == 1 for part in parts)


def paper_names(texts, suggested=(), roles=None):
    """Require independent evidence, not a guessed list of proper nouns."""
    corpus = "\n".join(texts.values())
    names = set()
    # A simple title-case word may name a dataset in a comparison table, yet
    # mean something ordinary elsewhere. Require prose evidence and exact case.
    prose = "\n".join(v for k, v in texts.items() if roles and roles.get(k) != "table")
    for k, label in texts.items():
        if (
            not roles
            or roles.get(k) != "table"
            or not re.fullmatch(r"[A-Z][a-z]{2,28}", label)
            or not _is_name(label)
        ):
            continue
        kind = r"(?i:dataset|benchmark|corpus|model|algorithm|method|library|framework|system)"
        if re.search(
            r"\b"
            + re.escape(label)
            + r"(?: +|(?: *,| +is) +(?:the|a|an) +[^.\n]{0,52}?)"
            + kind
            + r"\b",
            prose,
        ):
            names.add(label)
    for m in DECLARED.finditer(corpus):
        candidate = m[1].rstrip(".")
        if _is_name(candidate):
            names.add(candidate)
    # A styled identifier (or one followed by a parenthesized acronym) can
    # be detected by the terminology pass even without a declaration cue.
    for value in suggested if isinstance(suggested, list) else []:
        if not isinstance(value, str) or not _is_name(value) or value not in corpus:
            continue
        # Single-capital names are ambiguous. Require independent contextual
        # evidence, rather than treating every capitalized word as an identifier.
        as_name = re.search(
            r"(?<![A-Za-z0-9_])"
            + _term_pattern(value)
            + r"(?=\s*(?:\([A-Za-z][A-Za-z0-9-]{1,15}\)|\s+(?i:dataset|benchmark|corpus|model|algorithm|method|library|framework|system)s?\b))",
            corpus,
        )
        if re.search(r"[a-z][A-Z]|[0-9]|[A-Z]{2}", value) or as_name:
            names.add(value)
    return sorted(names, key=lambda x: (-len(x), x))[:80]


def _identifier(word):
    if word in COMMON:
        return False
    if IDENTIFIER.fullmatch(word):
        return True
    if re.search(r"[a-z][A-Z]", word):
        return len(word) > 2
    if re.fullmatch(r"[A-Z]{2,10}s?", word):
        return word not in {
            "ON",
            "TO",
            "AS",
            "OF",
            "IN",
            "WITH",
            "AND",
            "OR",
            "AN",
            "FOR",
            "THIS",
            "THE",
            "BY",
            "IS",
            "WE",
            "OUR",
            "IF",
            "ALL",
            "FROM",
            "NOT",
            "NO",
            "YES",
            "METHOD",
            "MODEL",
            "RESULTS",
            "DATA",
            "TABLE",
            "FIGURE",
            "ABSTRACT",
            "RELATED",
            "WORK",
        }
    return bool(
        re.fullmatch(r"[A-Z][A-Za-z]+-(?:[A-Z][a-zA-Z]+)(?:-[A-Z][a-zA-Z]+)*", word)
        and re.search(r"[a-z][A-Z]|[A-Z]{2}", word)
    )


def spans(text, *, ai, names, personal=()):
    """Prefer a whole proper name to a short technical term within it."""
    occupied = [m.span() for m in TOKEN.finditer(text)]
    reserved = []
    candidates = []
    # In ablations, "A: ..., B: ..." defines identifiers, not directions.
    # Preserve the letter without imposing English punctuation on the caption.
    for m in re.finditer(r"(?<![A-Za-z0-9_])[A-Z](?=\s*[:：])", text):
        candidates.append((m.start(), m.end(), m[0]))
    if personal:
        for a, b, entry in matches(personal, text):
            if entry.zh == text[a:b]:
                candidates.append((a, b, entry.zh))
            else:
                reserved.append((a, b))
    for name in names:
        for m in re.finditer(r"(?<![A-Za-z0-9_])" + _term_pattern(name) + r"(?![A-Za-z0-9_])", text):
            candidates.append((m.start(), m.end(), m[0]))
    if ai:
        for kind, rx, display in _rules():
            for m in rx.finditer(text):
                if not _ordinary_use(kind, m, text):
                    candidates.append((m.start(), m.end(), display or m[0]))
        for m in WORD.finditer(text):
            if _identifier(m[0]):
                candidates.append((m.start(), m.end(), m[0]))
            elif "-" in m[0]:
                # "GPU-based" and "LLM-powered" contain the same identifiers
                # as standalone GPU and LLM. Protect the stem, not the adjective.
                stem = m[0].split("-", 1)[0]
                if _identifier(stem):
                    candidates.append((m.start(), m.start() + len(stem), stem))
    result = []
    for a, b, value in sorted(candidates, key=lambda t: (t[0], -t[1])):
        if any(x < b and y > a for x, y in occupied + reserved):
            continue
        occupied.append((a, b))
        result.append((a, b, value))
    return result


def lock(text, positions):
    tokens = {}
    start = 0
    out = []
    for a, b, display in positions:
        token = f"[[V{len(tokens)}]]"
        tokens[token] = " ".join(display.split())
        out.extend((text[start:a], token))
        start = b
    out.append(text[start:])
    return "".join(out), tokens


def unlock(text, tokens):
    if not tokens:
        return text
    if Counter(VERBATIM.findall(text)) != Counter(tokens.keys()):
        raise ValueError("英文专名标记缺失或重复")

    # Separate Latin terms from adjacent Chinese, leaving punctuation and TeX untouched.
    def render(m):
        name = tokens[m[0]]
        left = text[m.start() - 1 : m.start()] if m.start() else ""
        right = text[m.end() : m.end() + 1]
        return (
            (" " if re.match(r"[一-鿿]", left) else "")
            + name
            + (" " if re.match(r"[一-鿿]", right) else "")
        )

    return VERBATIM.sub(render, text)


def protect(items, index, names):
    masked = {}
    copies = {}
    plain = {}
    for key, source in items.items():
        selected = spans(source, ai=index.ai, names=names, personal=index.personal)
        text, values = lock(source, selected)
        if values:
            copies[key] = values
        if values and not re.search("[A-Za-z]{2}", TOKEN.sub("", text)):
            plain[key] = text
        else:
            masked[key] = text
    return masked, copies, plain
