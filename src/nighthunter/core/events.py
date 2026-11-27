"""In-process typed event bus, persisted and streamed to the Agent Console over SSE."""

from __future__ import annotations

import asyncio
import contextlib
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from .models import utcnow

EventKind = Literal[
    "run_started", "started", "reasoning", "tool_call", "result", "error", "log",
    "node", "budget", "artifact", "done",
]


@dataclass
class Event:
    agent: str
    kind: EventKind
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    hunt_id: int | None = None
    ts: datetime = field(default_factory=utcnow)
    seq: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq, "agent": self.agent, "kind": self.kind,
            "message": self.message, "data": self.data, "hunt_id": self.hunt_id,
            "ts": self.ts.isoformat() + "Z",
        }


class EventBus:
    """Fan-out bus: history ring buffer + per-subscriber queues (SSE)."""

    def __init__(self, history: int = 2000) -> None:
        self._subscribers: list[asyncio.Queue[Event]] = []
        self._history: deque[Event] = deque(maxlen=history)
        self._seq = 0
        self.sink: Any = None  # optional callable(Event) for DB persistence

    def subscribe(self) -> asyncio.Queue[Event]:
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=1000)
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event]) -> None:
        with contextlib.suppress(ValueError):
            self._subscribers.remove(queue)

    def emit(
        self, agent: str, kind: EventKind, message: str = "",
        data: dict[str, Any] | None = None, hunt_id: int | None = None,
    ) -> Event:
        self._seq += 1
        event = Event(agent=agent, kind=kind, message=message, data=data or {},
                      hunt_id=hunt_id, seq=self._seq)
        self._history.append(event)
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:  # slow consumer: drop, never block agents
                pass
        if callable(self.sink):
            try:
                self.sink(event)
            except Exception:  # persistence must never break a hunt
                pass
        return event

    def history(self, since: int = 0, hunt_id: int | None = None) -> list[Event]:
        return [
            e for e in self._history
            if e.seq > since and (hunt_id is None or e.hunt_id == hunt_id)
        ]

    def clear(self) -> None:
        self._history.clear()
        self._seq = 0


BUS = EventBus()


def make_db_sink(settings: Any) -> Any:
    """Persist every event to agent_events so the Agent Console survives restarts."""
    from .db import session_scope
    from .models import AgentEvent

    def sink(event: Event) -> None:
        with session_scope(settings) as session:
            session.add(AgentEvent(agent=event.agent, kind=str(event.kind),
                                   message=event.message[:2000], data=event.data,
                                   hunt_id=event.hunt_id))

    return sink
