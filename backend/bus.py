"""In-process fan-out for Server-Sent Events, with a small replay buffer so a
browser EventSource that reconnects with Last-Event-ID does not miss request
status changes.
"""
from __future__ import annotations

import asyncio
import json
from collections import deque

SSE_EVENTS = frozenset({"state", "ack", "evt", "bridge", "request",
                        # v1.2 campus events (summaries only: no magic-link tokens on SSE)
                        "email", "notice", "bookings"})


def format_sse(event: str, data: dict, event_id: int | None = None) -> str:
    body = json.dumps(data, separators=(",", ":"))  # single line -> one data: field
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {body}\n\n"


class EventBus:
    def __init__(self, replay: int = 256, queue_max: int = 2000):
        self._subs: set[asyncio.Queue] = set()
        self._buf: deque[tuple[int, str, dict]] = deque(maxlen=replay)
        self._next_id = 1
        self._queue_max = queue_max
        self.dropped_subscribers = 0

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def publish(self, event: str, data: dict) -> None:
        assert event in SSE_EVENTS, event
        eid = self._next_id
        self._next_id += 1
        self._buf.append((eid, event, data))
        for q in list(self._subs):
            try:
                q.put_nowait((eid, event, data))
            except asyncio.QueueFull:
                # A stuck client must not grow memory forever: drop it; EventSource reconnects.
                self._subs.discard(q)
                self.dropped_subscribers += 1
                while not q.empty():
                    q.get_nowait()
                q.put_nowait(None)  # tells the stream generator to end

    def subscribe(self, last_event_id: str | None = None) -> tuple[asyncio.Queue, list[tuple[int, str, dict]]]:
        q: asyncio.Queue = asyncio.Queue(maxsize=self._queue_max)
        replay: list[tuple[int, str, dict]] = []
        if last_event_id:
            try:
                last = int(last_event_id)
            except ValueError:
                last = None
            if last is not None and last < self._next_id:
                replay = [item for item in self._buf if item[0] > last]
        self._subs.add(q)
        return q, replay

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def close_all(self) -> None:
        for q in list(self._subs):
            while not q.empty():
                q.get_nowait()
            q.put_nowait(None)
        self._subs.clear()
