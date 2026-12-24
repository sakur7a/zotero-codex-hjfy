"""Language and fidelity checks shared by the TeX and PDF translation paths."""

import re
from collections import Counter

from paper_context import norm, contains
from quantities import signature
from ai_terminology import IDENTIFIER
from verbatim import VERBATIM
from tex_segments import TOKEN, valid_tokens

# Hints, flags and glossary entries are evidence for an editor, not text replacements.
NEGATION = re.compile(r"\b(?:not|never|neither|without|no|cannot|failed to|didn't|doesn't)\b", re.I)
ZH_NEGATION = re.compile("不|未|无|非|否|没|缺|避|难|拒|仅|免|而非|失败")
HEDGE = re.compile(r"\b(?:may|might|could|potentially|appears? to|suggests?)\b", re.I)
ZH_HEDGE = re.compile("可能|或|可|有望|似乎|暗示|提示|表明|有助")
NEUTRAL_COMPARISON = re.compile(
    r"\b(?:compared (?:with|to)|on[- ]par|comparable|competitive|similar performance|"
    r"consistent with|no significant difference|non[- ]inferior)\b",
    re.I,
)
SUPERIORITY = re.compile(
    r"\b(?:outperform\w*|superior|surpass\w*|more accurate|better|exceed\w*|beat\w*)\b", re.I
)
ZH_SUPERIOR = re.compile(r"胜过|优于|超越|超过了|领先于|好于|更胜|更优|优胜")
AWKWARD = re.compile(
    r"通过[^。；！？]{3,50}的方式|进行(?:了)?(?:实施|执行)|(?:由|通过).{2,35}来进行|"
    r"(?:的[^。；，！？]{1,13}){3}|(?:[^\s，。；：]{2,8}性){3}|[0-9]\s*百万|"
    r"被[^，。]{2,15}所|旨在推动.{6,32}的研究"
)
LARGE_TOKEN = re.compile(r"\[\[[HN]\d+\]\]")
BAD_CODE = re.compile(r"[\\{}$%#&_^~]")
# Dates like 'May' → '5月' and spelled-out counts are not necessarily fabricated.
WORDS = """zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen
fifteen sixteen seventeen eighteen nineteen twenty""".split()
ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split()
MONTHS = "january february march april may june july august september october november december".split()
SPELLED = {word: i for i, word in enumerate(WORDS)}
for i, (month, ordinal) in enumerate(zip(MONTHS, ORDINALS), 1):
    SPELLED.update({month: i, month[:3]: i, ordinal: i})


def number_check(source, target):
    """Reject changed values, signs and percentages, but allow equivalent scale/format."""
    before = signature(source)
    after = signature(target)
    if before == after:
        return
    if before - after:
        raise ValueError("数字、倍率或百分比缺失或改变")
    allowed = Counter((SPELLED[w], None) for w in re.findall(r"[a-z]+", source.lower()) if w in SPELLED)
    if after - before - allowed:
        raise ValueError("译文新增数字或单位")


def stronger_claim(source, target):
    """A review signal, not a statement of statistical significance."""
    if (
        NEUTRAL_COMPARISON.search(source)
        and not SUPERIORITY.search(source)
        and ZH_SUPERIOR.search(target)
    ):
        return True
    if re.search(r"\b(?:significant\w*|statistic\w*)\b", source, re.I) is None and re.search(
        "统计显著|显著性检验|显著优于", target
    ):
        return True
    return False


def validate_row(source, target, mode, hints=None):
    if not isinstance(target, str) or not target.strip():
        raise ValueError("译文为空")
    if Counter(VERBATIM.findall(source)) != Counter(VERBATIM.findall(target)):
        raise ValueError("术语或方法名标记缺失或重复")
    panels = r"[(（]\s*([a-zA-Z])\s*[)）]"
    if Counter(re.findall(panels, source)) - Counter(re.findall(panels, target)):
        raise ValueError("插图分组标号缺失或被改写")
    if mode == "tex":
        if not valid_tokens(source, target) or BAD_CODE.search(target):
            raise ValueError("保护标记或排版语法改变")
        if hints:
            for m in LARGE_TOKEN.finditer(target):
                token = m[0]
                hint = hints.get(token, "")
                if re.search(r"\d(?:万亿|万|亿)$", hint) and re.match(
                    r"\s*(?:万亿|万|亿|百万|千万|十亿)", target[m.end() :]
                ):
                    raise ValueError("重复数量级")
        source = TOKEN.sub(" ", source)
        target = TOKEN.sub(" ", target)
    else:
        source = VERBATIM.sub(" ", source)
        target = VERBATIM.sub(" ", target)
    if not target.strip() and re.search("[A-Za-z]{2}", source):
        raise ValueError("只有保护标记")
    if Counter(IDENTIFIER.findall(source)) - Counter(IDENTIFIER.findall(target)):
        raise ValueError("带版本号的名称或标识发生变化")
    number_check(source, target)
    if len(source.split()) > 18 and source.strip() == target.strip():
        raise ValueError("长段落未翻译")


def risks(source, target, role, senses, recovered):
    """Rank uncertain passages, without overwriting their wording by rule."""
    findings = []
    if recovered:
        findings.append((12, "smooth the recovered fragments into a single grammatical passage"))
    if NEGATION.search(source) and not ZH_NEGATION.search(target):
        findings.append((12, "check negation and exclusions"))
    if HEDGE.search(source) and not ZH_HEDGE.search(target):
        findings.append((8, "check uncertainty; do not strengthen conclusions"))
    if stronger_claim(source, target):
        findings.append(
            (15, "no claim of superiority or statistical significance without explicit evidence")
        )
    if any(contains(norm(source), s["phrase"]) and s["zh"] not in target for s in senses):
        findings.append((7, "verify the intended technical sense in this passage"))
    if AWKWARD.search(target):
        findings.append((6, "remove calques and excessive nominalization"))
    if re.search(r"\b(?:per|each|every)\b", source, re.I) and len(re.findall(r"\d+", source)) >= 2:
        findings.append((4, "attach each quantity to the right object and denominator"))
    if len(re.findall(r"\d+(?:\.\d+)?(?:万亿|万|亿)", source)) >= 2:
        findings.append((7, "verify scaled counts, units, qualifiers and their respective objects"))
    if role == "caption" and len(source) > 230:
        findings.append((3, "clarify what each panel shows"))
    if len(source) > 320 and (len(target) < 0.16 * len(source) or len(target) > len(source)):
        findings.append((9, "check for omissions or repeated material"))
    if any(len(s) > 128 for s in re.split("[。？！]", TOKEN.sub("", target))):
        findings.append((4, "split a long sentence at its logical boundaries"))
    return findings


def choose_review(items, results, texts, roles, senses, recovered, terms=None, pairs=()):
    """One bounded review for the introduction plus high-risk text from later sections."""
    chosen = {}
    scored = []
    intro = 0
    for i, (key, value) in enumerate(items.items()):
        role = roles.get(key, "prose")
        findings = risks(texts[key], results[key], role, senses, key in recovered)
        if terms:
            findings.extend(terms.flags(key, results[key]))
        if re.findall(r"\[\[N\d+\]\]", value) != re.findall(r"\[\[N\d+\]\]", results[key]):
            findings.append(
                (10, "verify each moved number against the object, relation and unit it modifies")
            )
        if re.findall(r"\[\[S\d+\]\]", value) != re.findall(r"\[\[S\d+\]\]", results[key]):
            findings.append(
                (12, "check variable-to-noun bindings after reordering; never exchange symbols")
            )
        if role in ("title", "abstract") or (i < 12 and role == "prose" and intro < 1400):
            if intro + len(value) <= 2400 or not chosen:
                intro += len(value)
                chosen[key] = ["align title, abstract and definitions"] + [r for _, r in findings]
                continue
        if findings:
            scored.append((sum(score for score, _ in findings), key, [r for _, r in findings]))
    size = intro
    # Reserve space for cross-section comparisons, still one review request.
    linked = 0
    for priority, phrase, pair in pairs:
        if linked >= 3:
            break
        extra = sum(len(items[k]) for k in pair if k not in chosen)
        if extra + size - intro > (1700 if priority else 900):
            continue
        linked += 1
        size += extra
        for k in pair:
            chosen.setdefault(k, []).append(
                "compare the sense of " + phrase + " in blocks " + " / ".join(pair)
            )
    for _, key, reasons in sorted(scored, key=lambda row: -row[0]):
        if key in chosen:
            chosen[key].extend(reasons)
            continue
        if size + len(items[key]) > 5900 or len(chosen) >= 20:
            continue
        chosen[key] = reasons
        size += len(items[key])
    return {k: chosen[k] for k in items if k in chosen}


def finish_spacing(text, hints):
    """Apply spacing only to checked prose, before restoring syntax and names."""
    for marker, display in hints.items():
        if display in (r"\eg", r"\eg{}"):
            # The typesetting layer localizes this macro already.
            text = re.sub(r"例如[ \t]*" + re.escape(marker), lambda _: marker, text)
            text = re.sub(re.escape(marker) + r"[ \t]*例如", lambda _: marker, text)
        if re.search(r"\d(?:万亿|万|亿)$", display):
            text = re.sub(re.escape(marker) + r"[ \t]+(?=[一-鿿])", lambda _: marker, text)
    text = re.sub(r"(?<=\d)(万亿|万|亿)[ \t]+(?=[一-鿿])", r"\1", text)
    return re.sub(r"[ \t]+(?=[，。；、：？！）】])", "", text)
