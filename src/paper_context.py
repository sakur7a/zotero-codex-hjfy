"""Context for an academic translation. No cross-document terminology is retained."""

from collections import Counter, defaultdict
import re

from compat import endgroup
from references import uncomment
from tex_segments import TOKEN, restore

FIELD = re.compile(
    r"\\(title|icmltitle|icmltitlerunning|subtitle|section|subsection|subsubsection|"
    r"chapter|part|paragraph|subparagraph|abstract|captionof\s*\{(?:figure|table)\}|caption|subcaption|footnote|footnotetext)"
    r"\*?\s*(?:\[[^]]*\]\s*)?\{"
)
ENVIRONMENT = re.compile(r"\\begin\s*\{(abstract|tabular\*?|tabularx|longtable|tabularray)\}")
ENGLISH = re.compile(r"[a-zA-Z]+(?:[-'][a-zA-Z]+)*")
STOP = set(
    """the and for with are from that this our can have was were their which
has not more than when how other between both these into each also such under new
may only where used using use all well but its they here one most does these some
there over through per data based show shown different first then two second paper
results approach table figure section model models method methods""".split()
)


def tex_roles(parts):
    """Derive roles from balanced TeX arguments, including nested captions."""
    offsets = []
    strings = []
    cursor = 0
    for part in parts:
        if isinstance(part, str):
            text = part
        else:
            offsets.append(cursor)
            text = restore(part, part[0])
        strings.append(text)
        cursor += len(text)
    source = uncomment("".join(strings))
    spans = []
    for m in ENVIRONMENT.finditer(source):
        closing = re.search(r"\\end\s*\{" + re.escape(m[1]) + r"\}", source[m.end() :])
        if closing:
            role = "abstract" if m[1] == "abstract" else "table"
            spans.append((m.end(), m.end() + closing.start(), role))
    for m in FIELD.finditer(source):
        end = endgroup(source, m.end() - 1)
        if end:
            role = "heading"
            if "title" in m[1]:
                role = "title"
            elif "caption" in m[1]:
                role = "caption"
            elif "footnote" in m[1]:
                role = "footnote"
            elif m[1] == "abstract":
                role = "abstract"
            spans.append((m.end(), end - 1, role))
    spans.sort()
    current = []
    index = 0
    for position in offsets:
        while index < len(spans) and spans[index][0] <= position:
            current.append(spans[index])
            index += 1
        current = [s for s in current if position < s[1]]
        yield current[-1][2] if current else "prose"


def readable(text, hints):
    """Plain context for terminology; never use it to reconstruct source code."""

    def describe(m):
        hint = hints.get(m[0], "")
        if hint in ("format start", "format end"):
            return ""
        if hint in ("line break", "space", "") or hint.startswith(("\\", "$")):
            return " "
        return hint

    return " ".join(TOKEN.sub(describe, text).split())


def norm(value):
    return " ".join(value.casefold().split())


def contains(text, term):
    # Do not ground a short word inside a longer, unrelated word.
    return re.search(r"(?<![a-z0-9])" + re.escape(norm(term)) + r"(?![a-z0-9])", text) is not None


def collocations(text, headings):
    """Sample different usages of recurring words, not just frequent bigrams."""

    def family(word):
        # Only for retrieving examples; never conflate the meanings in the glossary.
        if len(word) > 5 and word.endswith("s") and not word.endswith(("ss", "is", "us")):
            word = word[:-1]
        if len(word) > 7 and word.endswith(("ional", "ural")):
            word = word[:-2]
        return word

    topics = {family(w) for w in ENGLISH.findall(headings.lower()) if w not in STOP}
    frequencies = Counter()
    uses = defaultdict(Counter)
    for sentence in re.split(r"[^A-Za-z \t'-]", text):
        words = ENGLISH.findall(sentence.lower())
        for a, b in zip(words, words[1:]):
            if min(len(a), len(b)) <= 2 or a in STOP or b in STOP:
                continue
            pair = a + " " + b
            frequencies[pair] += 1
            for word in (a, b):
                uses[family(word)][pair] += 1

    def score(w):
        return (w in topics, len(uses[w]), sum(uses[w].values()))

    contrasts = {}
    for w in sorted(uses, key=score, reverse=True):
        if len(uses[w]) < 2 or len(w) < 4:
            continue
        contrasts[w] = [key for key, _ in uses[w].most_common(8)]
        if len(contrasts) == 18:
            break
    repeated = [key for key, count in frequencies.most_common(45) if count > 1]
    return contrasts, repeated


def prepare(items, roles, meanings):
    texts = {k: readable(v, meanings.get(k, {})) for k, v in items.items()}
    text = "\n".join(texts.values())
    headings = [v for k, v in texts.items() if roles.get(k) in ("title", "heading") and v]
    intro = [v for k, v in texts.items() if roles.get(k) in ("title", "abstract")]
    head = "\n".join(headings)[:1250]
    contrasts, frequent = collocations(text, head)
    excerpts = [text[i : i + 390] for i in range(3000, len(text), max(390, len(text) // 7))]
    outline = dict(
        opening=text[:3000],
        headings=head,
        excerpts=excerpts,
        frequent=[term for term in frequent if not any(term in pairs for pairs in contrasts.values())],
        contrasting_uses=contrasts,
    )
    summary = "\n".join(intro)
    if summary and not all(part in outline["opening"] for part in intro):
        outline["title_and_abstract"] = summary[:1450]
    return text, outline, texts, (summary if len(summary) >= 180 else text)[:1500]


def parse_senses(values, source):
    """Keep contextual alternatives only when a supporting phrase occurs verbatim."""
    if not isinstance(values, list):
        return []
    text = norm(source)
    result = []
    seen = set()
    for entry in values:
        if not isinstance(entry, dict):
            continue
        phrase, zh, sense = [entry.get(k) for k in ("phrase", "zh", "sense")]
        if not all(
            isinstance(x, str) and 1 <= len(x) <= 100 and not re.search(r"[\r\n\\{}]|\[\[", x)
            for x in (phrase, zh, sense)
        ):
            continue
        if (
            len(ENGLISH.findall(phrase)) < 2
            or not re.search("[一-鿿]", zh)
            or not contains(text, phrase)
            or norm(phrase) in seen
        ):
            continue
        result.append(dict(phrase=phrase, zh=zh, sense=sense))
        seen.add(norm(phrase))
        if len(result) == 20:
            break
    return result


def context_for(keys, texts, roles, senses, glossary):
    block_roles = {k: roles[k] for k in keys if roles.get(k, "prose") != "prose"}
    selection = norm("\n".join(texts[k] for k in keys))
    selected = [s for s in senses if contains(selection, s["phrase"])]
    # A phrase that needs disambiguation should not also receive a competing
    # unconditional translation for its component words.
    relevant = {}
    for term, zh in glossary.items():
        if contains(selection, term) and not any(contains(norm(s["phrase"]), term) for s in selected):
            relevant[term] = zh
    return dict(roles=block_roles, phrase_senses=selected, glossary=relevant)


def parallel_usages(texts, roles, index):
    """Find collocations repeated across different kinds of passages.

    These are candidates for comparison only. A common head word alone
    is not enough to infer that two expressions need the same translation.
    """
    occurrences = defaultdict(list)
    ambiguous = set()
    for key, text in texts.items():
        if roles.get(key) == "table":
            continue
        for term, entry in index.by_key.get(key, {}).items():
            if entry.zh == "按语境":
                ambiguous.add(norm(term))
        for sentence in re.split(r"[^a-zA-Z \t-]", text):
            words = ENGLISH.findall(sentence.lower())
            for a, b in zip(words, words[1:]):
                if min(len(a), len(b)) < 3 or a in STOP or b in STOP:
                    continue
                ids = occurrences[a + " " + b]
                if not ids or ids[-1] != key:
                    ids.append(key)
    result = []
    for phrase, ids in occurrences.items():
        if len(ids) < 2:
            continue
        priority = bool(ambiguous.intersection(phrase.split()) or phrase in ambiguous)
        if not priority and len(ids) < 3:
            continue
        pair = []
        for role in ("prose", "caption", "abstract", "heading", "title"):
            choices = [k for k in ids if roles.get(k, "prose") == role]
            if choices:
                pair.append(min(choices, key=lambda k: len(texts[k])))
        if len(pair) >= 2:
            result.append((priority, phrase, pair[:2]))
    return sorted(result, key=lambda item: not item[0])
