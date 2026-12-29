"""What every agent must provide, independent of framework and of gRPC."""
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Info:
    agent_id: str
    framework: str
    framework_version: str
    model: str
    description: str


@dataclass(frozen=True)
class Passage:
    doc_id: str
    chunk_id: str
    score: float
    rank: int


@dataclass(frozen=True)
class Retrieved:
    passages: list[Passage]


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass
class Final:
    text: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model_calls: int = 0
    notes: dict[str, str] = field(default_factory=dict)


Event = Retrieved | TextDelta | Final


class Agent(Protocol):
    info: Info

    def answer(self, question: str) -> AsyncIterator[Event]:
        """Yield at most one Retrieved, then deltas, then exactly one Final."""
        ...
