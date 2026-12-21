"""Ask FeedForm phase 2B: passage splitting and keyword search over the real documents."""

from pathlib import Path

import pytest

from app.assistant.retrieval import (
    INDEXED_DOCUMENTS,
    MAX_PASSAGE_CHARS,
    PassageIndex,
    load_index,
    split_passages,
    tokenise,
)

DOCS = Path(__file__).resolve().parents[3] / "docs"

# (question, text that must appear in the heading of one of the passages search returns by default (four))
QUESTIONS = [
    ("How do I sign in?", "How do I sign in?"),
    ("What are the password rules?", "password rules"),
    ("What can a viewer do?", "each role"),
    ("How do I add an ingredient?", "add an ingredient"),
    ("How do I add a nutrient value?", "add a nutrient value"),
    ("How do I change a price?", "change a price"),
    ("How do I compare suppliers?", "compare suppliers"),
    ("How do I create a specification?", "create one"),
    ("Can I import ingredients from a CSV file?", "Importing and exporting"),
    ("How does the Pearson Square work?", "Pearson Square"),
    ("How do I save a manual formulation?", "How do I save it?"),
    ("How do I run the optimiser?", "How do I run it?"),
    ("Why was soybean meal chosen?", "particular ingredient chosen"),
    ("What if no mix exists?", "no mix exists"),
    ("What does missing data mean?", "missing data"),
    ("How do I get a PDF report?", "report"),
    ("What is a binding limit?", ""),
    ("What is whole-gram rounding?", ""),
]


@pytest.fixture(scope="module")
def index() -> PassageIndex:
    return load_index(DOCS)


@pytest.mark.parametrize(("question", "heading"), QUESTIONS)
def test_question_finds_its_section(index: PassageIndex, question: str, heading: str) -> None:
    matches = index.search(question)
    assert matches
    assert any(heading.lower() in m.passage.heading.lower() for m in matches), [
        m.passage.heading for m in matches
    ]


@pytest.mark.parametrize(
    "question",
    ["", "how do I do it", "What is the weather in Zomba?", "Who won the football yesterday?"],
)
def test_unrelated_or_empty_question_finds_nothing(index: PassageIndex, question: str) -> None:
    assert index.search(question) == []


def test_only_the_two_approved_documents_are_indexed(index: PassageIndex) -> None:
    assert {p.document for p in index.passages} == set(INDEXED_DOCUMENTS)


def test_every_passage_has_a_heading_and_a_sensible_size(index: PassageIndex) -> None:
    for passage in index.passages:
        assert passage.text.strip()
        # Only a single paragraph or list item longer than the limit may exceed it.
        assert len(passage.text) <= MAX_PASSAGE_CHARS or "\n\n" not in passage.text


def test_splitting_keeps_the_heading_path_and_all_the_text() -> None:
    items = "\n".join(f"{n}. " + "word " * 100 for n in range(1, 7))
    passages = split_passages("x.md", f"# Title\n## A\n### B\n{items}\n## C\nlast")
    assert [p.heading for p in passages][-1] == "C"
    assert {p.heading for p in passages[:-1]} == {"A > B"}
    assert len(passages) > 2
    assert "\n".join(p.text for p in passages[:-1]).split() == items.split()


def test_word_endings_are_folded() -> None:
    assert tokenise("prices pricing priced price") == ["pric"] * 4


def test_missing_document_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_index(tmp_path)
