"""Keyword search over the two documents Ask FeedForm may quote (phase 2B).

BM25 ranking, in memory, standard library only. No model call, database or endpoint.
"""

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

INDEXED_DOCUMENTS = ("USER_GUIDE.md", "FORMULATION_METHODOLOGY.md")
MAX_PASSAGE_CHARS = 1500

_K1 = 1.5
_B = 0.75
_HEADING_WEIGHT = 3
_MIN_COVERAGE = 0.3

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST_ITEM = re.compile(r"^(\d+\.|[-*])\s+")
_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a about an and any are as at be been but by can could did do does for from get had has have "
    "how i if in into is it its me my no not of on or our should so than that the their them then "
    "there these they this to us was we were what when where which who why will with would you "
    "your".split()
)


@dataclass(frozen=True)
class Passage:
    document: str
    heading: str
    text: str


@dataclass(frozen=True)
class Match:
    passage: Passage
    score: float


def _stem(word: str) -> str:
    """Fold the common English endings, so that "prices" and "pricing" find "price"."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    for ending in ("ing", "ed"):
        if len(word) > len(ending) + 2 and word.endswith(ending):
            word = word[: -len(ending)]
            break
    else:
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def tokenise(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOPWORDS]


def _blocks(lines: Sequence[str]) -> list[str]:
    """Paragraphs, tables and single list items: the places a long section may be cut."""
    blocks: list[list[str]] = []
    start_new = True
    for line in lines:
        if not line.strip():
            start_new = True
            continue
        if start_new or _LIST_ITEM.match(line):
            blocks.append([])
            start_new = False
        blocks[-1].append(line.rstrip())
    return ["\n".join(block) for block in blocks]


def _pack(blocks: Iterable[str]) -> list[str]:
    """Join blocks up to the size limit. A single longer block is kept whole, never cut."""
    packed: list[str] = []
    for block in blocks:
        if packed and len(packed[-1]) + len(block) + 1 <= MAX_PASSAGE_CHARS:
            packed[-1] += "\n" + block
        else:
            packed.append(block)
    return packed


def split_passages(document: str, markdown: str) -> list[Passage]:
    passages: list[Passage] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []

    def flush() -> None:
        heading = " > ".join(title for _, title in path)
        passages.extend(Passage(document, heading, text) for text in _pack(_blocks(body)))
        body.clear()

    for line in markdown.splitlines():
        found = _HEADING.match(line)
        if not found:
            body.append(line)
            continue
        flush()
        level = len(found[1])
        path = [entry for entry in path if entry[0] < level]
        if level > 1:  # the document title adds nothing to search or to show
            path.append((level, found[2].strip()))
    flush()
    return passages


class PassageIndex:
    def __init__(self, passages: Sequence[Passage]) -> None:
        self.passages = tuple(passages)
        self._counts = [
            Counter(tokenise(p.text) + tokenise(p.heading) * _HEADING_WEIGHT) for p in self.passages
        ]
        self._lengths = [sum(c.values()) for c in self._counts]
        self._average = sum(self._lengths) / max(len(self._lengths), 1) or 1.0
        frequency = Counter(term for counts in self._counts for term in counts)
        total = len(self.passages)
        self._idf = {
            term: math.log(1 + (total - n + 0.5) / (n + 0.5)) for term, n in frequency.items()
        }

    def search(self, question: str, limit: int = 4) -> list[Match]:
        """Best passages first. Empty when too little of the question is found anywhere in one."""
        terms = sorted(set(tokenise(question)))
        if not terms or limit < 1:
            return []
        matches: list[Match] = []
        for passage, counts, length in zip(self.passages, self._counts, self._lengths, strict=True):
            found = [t for t in terms if t in counts]
            if len(found) / len(terms) < _MIN_COVERAGE:
                continue
            norm = _K1 * (1 - _B + _B * length / self._average)
            score = sum(self._idf[t] * counts[t] * (_K1 + 1) / (counts[t] + norm) for t in found)
            matches.append(Match(passage, score))
        matches.sort(key=lambda m: -m.score)  # stable: ties keep document order
        return matches[:limit]


def load_index(docs_dir: Path) -> PassageIndex:
    """Read only the named documents; a missing one is an error, not a smaller index."""
    passages: list[Passage] = []
    for name in INDEXED_DOCUMENTS:
        passages += split_passages(name, (docs_dir / name).read_text(encoding="utf-8"))
    return PassageIndex(passages)
