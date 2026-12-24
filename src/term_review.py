"""Detect competing translations of a recurring phrase, then ask the editor.

Candidates are evidence, never permission to replace words globally. An edit
needs a matching source, an explicit block ID and the usual fidelity checks.
"""

from collections import Counter
import re

from ai_terminology import SENSE
from translation_checks import stronger_claim, validate_row


INSTRUCTIONS = """Also check term_variants. Each entry concerns one recurring English phrase.
Its samples show the block ID, source context and draft context. The candidate Chinese forms may
or may not be equivalent. For a single concept choose the established Chinese academic term,
considering the title and subject area, even if a more literal rendering is more frequent.
Do not conflate distinct meanings. In addition to translations, return
"wording":{"English phrase":{"use":"one listed form","ids":["block IDs needing that change"]}}.
Only list IDs where all occurrences have that meaning. Use {} when no correction is warranted.
IDs seen only in samples belong only in wording. Do not copy whole sample passages."""


def _alternative(form, text):
    # Match a related head or modifier, never arbitrary n-grams. Require a
    # second, independently attested example below before presenting a pair.
    n = len(form)
    for part in re.findall("[一-鿿]+", text):
        for i in range(len(part) - n + 1):
            candidate = part[i : i + n]
            if (candidate[:-2] == form[:-2] or candidate[2:] == form[2:]) and not re.search(
                "的|了|是|和|与|在|对|为|有|每|将|或|不|未|无|非|更|较|仅|至|把|从|及|而|于", candidate
            ):
                yield candidate


def _snippet(text, at, size):
    return text[max(0, at - 15) : at + size + 15]


def variants(items, drafts, texts, roles, glossary, index):
    """Only group short, repeatedly attested forms of a multi-word term."""
    result = {}
    for phrase, form in glossary.items():
        if len(result) >= 4:
            break
        if not re.fullmatch(r"[A-Za-z-]+(?: [A-Za-z-]+){1,4}", phrase) or not re.fullmatch(
            "[一-鿿]{4,10}", form
        ):
            continue
        rx = re.compile(r"(?<![\w-])" + re.escape(phrase) + r"(?![\w-])", re.I)
        matches = {}
        votes = Counter()
        for k in items:
            found = list(rx.finditer(texts[k]))
            if not found:
                continue
            if any(
                e.category == "用户" or e.zh == "按语境" or SENSE.search(e.note)
                for word, e in index.by_key.get(k, {}).items()
                if word.casefold() in phrase.casefold() or phrase.casefold() in word.casefold()
            ):
                continue
            matches[k] = found
            if drafts[k].count(form) < len(found):
                votes.update(set(_alternative(form, drafts[k].replace(form, " "))))
        if len(matches) < 4 or not any(
            roles.get(k) in ("title", "abstract", "heading") for k in matches
        ):
            continue
        for other, count in sorted(votes.items(), key=lambda p: (-p[1], p[0])):
            if count < 2 or other == form or other in glossary.values():
                continue
            samples = {}
            support = Counter()
            for k, found in matches.items():
                t = drafts[k]
                if len(found) != t.count(form) + t.count(other) or len(found) > 3:
                    continue
                hit = list(re.finditer(form + "|" + other, t))
                if len(hit) != len(found):
                    continue
                samples[k] = [
                    [_snippet(texts[k], a.start(), len(phrase)), _snippet(t, b.start(), len(form))]
                    for a, b in zip(found, hit)
                ]
                support.update(set(b[0] for b in hit))
            if min(support[form], support[other]) < 2:
                continue
            if not any(roles.get(k) in ("title", "abstract", "heading") for k in samples):
                continue
            result[phrase] = {"forms": [form, other], "samples": dict(list(samples.items())[:24])}
            break
    return result


def approved_edits(choices, proposals, items, drafts, texts, mode, meanings):
    edits = {}
    if not isinstance(choices, dict):
        return edits
    for phrase, options in proposals.items():
        choice = choices.get(phrase)
        if not isinstance(choice, dict) or choice.get("use") not in options["forms"]:
            continue
        target = choice["use"]
        before = next(s for s in options["forms"] if s != target)
        ids = choice.get("ids")
        if not isinstance(ids, list):
            continue
        for k in ids:
            if not isinstance(k, str) or k not in options["samples"] or k in edits:
                continue
            draft = drafts[k]
            if not draft.count(before) or draft.count(before) + draft.count(target) != len(
                options["samples"][k]
            ):
                continue
            new = draft.replace(before, target)
            try:
                validate_row(items[k], new, mode, meanings.get(k))
            except ValueError:
                continue
            if not stronger_claim(texts[k], new):
                edits[k] = {"phrase": phrase, "from": before, "to": target}
    return edits


def join_footnotes(items, translated, roles):
    """When punctuation spans a footnote, keep it on the side used by the source."""
    keys = list(items)
    for i, key in enumerate(keys[1:-1], 1):
        if roles.get(key) != "footnote":
            continue
        a, b = keys[i - 1], keys[i + 1]
        left, right = translated[a].rstrip(), translated[b].lstrip()
        if not left or not right or left[-1] != right[0] or right[0] not in "。？！":
            continue
        mark = {"。": ".", "？": "?", "！": "!"}[right[0]]
        if (
            left[:-1].strip()
            and items[b].lstrip().startswith(mark)
            and not items[a].rstrip().endswith(mark)
        ):
            translated[a] = left[:-1]
