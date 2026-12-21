"""Answer a question about how to use the app, from the indexed documents only."""

import re
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from app.assistant.client import ChatMessage, LLMClient
from app.assistant.prompts import NO_ANSWER, guide_messages
from app.assistant.retrieval import PassageIndex, load_index
from app.schemas.assistant import AssistantAnswer, AssistantSource

# The repository's docs/ folder. In the container the app is in /app, so this is /docs.
DOCS_DIR = Path(__file__).resolve().parents[3] / "docs"
MAX_ANSWER_TOKENS = 400

CANNOT_ANSWER = (
    "I can't answer that from the FeedForm documentation. "
    "Try asking how to do something in the app."
)

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_LIST_MARKER = re.compile(r"(?m)^\s*\d+[.)]\s+")


@lru_cache
def get_index() -> PassageIndex:
    """Built on first use. Restart the API after editing the documents."""
    return load_index(DOCS_DIR)


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def answer_question(
    question: str,
    history: Sequence[ChatMessage],
    index: PassageIndex,
    client: LLMClient,
) -> AssistantAnswer:
    passages = [m.passage for m in index.search(question)]
    if not passages:
        return AssistantAnswer(status="no_answer", answer=CANNOT_ANSWER)
    messages = guide_messages(question, passages, history)
    reply = client.chat(messages, max_tokens=MAX_ANSWER_TOKENS).strip()
    if not reply or NO_ANSWER in reply:
        return AssistantAnswer(status="no_answer", answer=CANNOT_ANSWER)
    # A figure found in neither the documents nor the question may be made up: say which.
    known = _numbers(question + "\n" + "\n".join(f"{p.heading}\n{p.text}" for p in passages))
    sources = dict.fromkeys((p.document, p.heading) for p in passages)
    return AssistantAnswer(
        status="answered",
        answer=reply,
        sources=[AssistantSource(document=d, heading=h) for d, h in sources],
        unverified_numbers=sorted(_numbers(_LIST_MARKER.sub("", reply)) - known),
    )
