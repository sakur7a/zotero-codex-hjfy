"""Retrieve terminology by the actual English usage. Never blindly substitute a Chinese word."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json
import re
import zipfile

# Strong contextual evidence, as opposed to single ambiguous words like "agent" or "model".
AI_SIGNAL = re.compile(
    r"\b(?:artificial intelligence|machine learning|deep learning|language models?|"
    r"foundation models?|computer vision|neural networks?|reinforcement learning|"
    r"large multimodal models?|generative models?|transformer (?:model|architecture)s?|"
    r"diffusion models?|model (?:training|inference)|supervised learning|"
    r"natural language processing|image generation|object detection|token embeddings?|"
    r"image patches|self[- ]attention|transformer blocks?|prompt engineering|prompt tuning|"
    r"token prediction|training tokens|visual tokens?|softmax|logits|neural models?|"
    r"deep neural|fine[- ]tuning|AI (?:agents?|systems?|models?))\b|"
    r"\b(?-i:LLMs?|VLMs?|MLLMs?|GPT-\d\w*|BERT|LoRA|ViT|RLHF|GRPO|CNNs?|NLP)\b",
    re.I,
)
HYPHENS = re.compile("[‐‑−–—]")
# High-value ambiguous terms to check when the chosen usage has two plausible senses.
SENSE = re.compile(
    r"\b(?:if|unless|only|when)\b|区分|不同于|不是|不等于|语境|混淆|区别|不主动|避免|仅指|另译|仅在"
)
IDENTIFIER = re.compile(
    r"(?<![A-Za-z0-9_])(?=[A-Za-z0-9./-]{1,47}[0-9])"
    r"(?:[A-Za-z]{2,}[A-Za-z0-9]*|[A-Z]\d+[A-Za-z0-9]*)"
    r"(?:[./-][A-Za-z0-9]+)*(?![A-Za-z0-9_])"
)


@dataclass(frozen=True)
class Entry:
    category: str
    variants: tuple
    zh: str
    note: str = ""


def read_resource(name):
    root = Path(__file__).parent
    if root.is_file():
        with zipfile.ZipFile(root) as archive:
            return archive.read(name).decode("utf-8-sig")
    return (root / name).read_text("utf-8-sig")


@lru_cache(maxsize=1)
def lexicon():
    entries = []
    for line in read_resource("ai_terms.tsv").splitlines()[1:]:
        if not line.strip():
            continue
        category, names, zh, *note = line.split("\t")
        entries.append(Entry(category, tuple(names.split(";")), zh, note[0] if note else ""))
    return tuple(entries)


def custom_terms(path=None):
    """An optional per-user JSON mapping; send only terms actually matched in this paper."""
    path = path or (Path.home() / "Documents" / "Codex HJFY" / "术语表.json")
    if not path.exists():
        return ()
    try:
        obj = json.loads(path.read_text("utf-8-sig"))
        if not isinstance(obj, dict) or len(obj) > 1000:
            raise ValueError
        entries = []
        for key, value in obj.items():
            if (
                not isinstance(value, str)
                or not value.strip()
                or not key.strip()
                or not re.match(r"[A-Za-z0-9]", key.strip())
                or max(len(key), len(value)) > 100
                or re.search(r"[\x00-\x1f{}\\]|\[\[", key + value)
            ):
                raise ValueError
            entries.append(Entry("用户", (key.strip(),), value.strip()))
        return tuple(entries)
    except (OSError, ValueError):
        print("WARN 个人术语表无效，请检查 UTF-8 JSON 格式，已跳过", flush=True)
        return ()


def spelling(text):
    return re.sub(r"[\s-]+", " ", HYPHENS.sub("-", text)).strip().lower()


def pattern(phrase, *, plural=True):
    words = spelling(phrase).split()
    if not words:
        raise ValueError("empty expression")
    last = words[-1]
    token = re.escape(last)
    if (
        plural
        and len(last) > 2
        and last.isalpha()
        and not last.endswith(("s", "ing", "ed", "tion", "ism", "ity", "ence", "ness"))
    ):
        if last.endswith("y") and last[-2] not in "aeiou":
            token = token[:-1] + "(?:y|ies)"
        else:
            token += "(?:es)?" if last.endswith(("ch", "sh", "x")) else "s?"
    return r"[-\s]+".join([re.escape(w) for w in words[:-1]] + [token])


@lru_cache(maxsize=4)
def matcher(entries):
    # Index the first character once. Backtracking through hundreds of named
    # alternatives at every word position is expensive on long proceedings.
    buckets = {}
    for entry in entries:
        for name in entry.variants:
            key = spelling(name)
            expr = pattern(name, plural=entry.category != "用户")
            buckets.setdefault(key[0], {}).setdefault(expr, entry)
    return {
        letter: [
            (re.compile(expr + r"(?![A-Za-z0-9_])", re.I), entry) for expr, entry in variants.items()
        ]
        for letter, variants in buckets.items()
    }


def matches(entries, text):
    if not entries:
        return
    by_initial = matcher(entries)
    text = HYPHENS.sub("-", text)
    stop = 0
    for start in re.finditer(r"(?<![A-Za-z0-9_])\S", text):
        a = start.start()
        if a < stop:
            continue
        best = None
        for rx, entry in by_initial.get(start[0].lower(), ()):
            m = rx.match(text, a)
            if m and m.end() > stop:
                stop = m.end()
                best = entry
        if best:
            yield a, stop, best


class TermIndex:
    """Built once per paper. A word's presence alone never enforces a preferred translation."""

    def __init__(self, texts, personal=None):
        personal = custom_terms() if personal is None else personal
        self.personal = personal
        active = bool(any(AI_SIGNAL.search(t) for t in texts.values()))
        candidates = {}
        anchors = set()
        for key, text in texts.items():
            hits = list(matches(lexicon(), text))
            candidates[key] = hits
            for _, _, e in hits:
                if (
                    e.category
                    in {"架构", "注意力", "训练", "强化学习", "语言", "智能体", "视觉", "生成"}
                    and " " in e.variants[0]
                ):
                    anchors.add(e.variants[0])
        jargon = {
            word.lower()
            for v in texts.values()
            for word in re.findall(
                r"\b(?:tokens?|tokenizers?|embeddings?|logits?|prompts?|patch(?:es)?)\b", v, re.I
            )
        }
        self.ai = (
            active
            or len(anchors) >= 2
            or len(jargon) >= 2
            and bool(
                jargon
                & {"token", "tokens", "embedding", "embeddings", "tokenizer", "tokenizers", "logits"}
            )
        )
        self.by_key = {}
        for key, text in texts.items():
            choices = {}
            overrides = list(matches(personal, text))
            for a, b, e in overrides:
                choices[" ".join(text[a:b].split())] = e
            if self.ai:
                for a, b, e in candidates[key]:
                    if any(x < b and y > a for x, y, _ in overrides):
                        continue
                    choices[" ".join(text[a:b].split())] = e
            if choices:
                self.by_key[key] = choices

    def selected(self, keys, limit=55):
        counts = {}
        choices = {}
        for k in keys:
            for name, e in self.by_key.get(k, {}).items():
                phrase = e.variants[0]
                counts[phrase] = counts.get(phrase, 0) + 1
                choices.setdefault(phrase, (name, e))

        def rank(key):
            _, e = choices[key]
            return (e.category == "用户", bool(SENSE.search(e.note)), counts[key], len(key))

        pairs = [choices[k] for k in sorted(choices, key=rank, reverse=True)[:limit]]
        return {name: e.zh + ("（" + e.note + "）" if e.note else "") for name, e in pairs}

    def guide(self, keys, data):
        explicit = {}
        for key in keys:
            for name, e in self.by_key.get(key, {}).items():
                if e.category == "用户":
                    explicit[name] = e.zh
        guide = self.selected(keys)
        if guide:
            data["terminology"] = guide
            if explicit:
                data["preferred"] = explicit
            # Suppress only exact competing default entries. A more specific usage
            # from a paper remains available as context for that complete phrase.
            bundled = {spelling(k) for k in guide}
            data["glossary"] = {k: v for k, v in data["glossary"].items() if spelling(k) not in bundled}
        return data

    def flags(self, key, target):
        findings = []
        for phrase, e in self.by_key.get(key, {}).items():
            if e.zh in target and e.zh != "按语境":
                continue
            if e.category == "用户":
                findings.append((11, "check the user's equivalent for " + phrase))
            elif SENSE.search(e.note) or e.zh == "按语境":
                findings.append((5, "disambiguate " + phrase + " using local evidence"))
            elif len(phrase.split()) >= 2:
                findings.append((3, "check the technical term " + phrase))
        return sorted(findings, reverse=True)[:2]
