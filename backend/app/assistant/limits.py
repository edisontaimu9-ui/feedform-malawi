"""Per-person rate limit and a cap on model calls in progress (phase 2C).

Held in memory: the API runs as one process. A restart clears the counts.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from app.core.errors import AppError

PER_PERSON = 10
WINDOW_SECONDS = 60.0
MAX_AT_ONCE = 2


class AssistantBusyError(AppError):
    status_code = 429
    code = "ASSISTANT_BUSY"


class Limits:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._asked: dict[int, deque[float]] = {}
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(MAX_AT_ONCE)

    def count_question(self, user_id: int) -> None:
        with self._lock:
            now = self._clock()
            asked = self._asked.setdefault(user_id, deque())
            while asked and now - asked[0] >= WINDOW_SECONDS:
                asked.popleft()
            if len(asked) >= PER_PERSON:
                wait = math.ceil(WINDOW_SECONDS - (now - asked[0]))
                raise AssistantBusyError(
                    f"Too many questions. Try again in {wait} seconds.",
                    headers={"Retry-After": str(wait)},
                )
            asked.append(now)

    @contextmanager
    def model_slot(self) -> Iterator[None]:
        """Refuse at once rather than queue: waiting requests would tie up the server."""
        if not self._slots.acquire(blocking=False):
            raise AssistantBusyError(
                "Ask FeedForm is busy. Try again shortly.", headers={"Retry-After": "10"}
            )
        try:
            yield
        finally:
            self._slots.release()
