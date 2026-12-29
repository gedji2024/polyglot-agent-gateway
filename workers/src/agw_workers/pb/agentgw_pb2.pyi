from collections.abc import Iterable as _Iterable
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar

from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from google.protobuf.internal import containers as _containers

DESCRIPTOR: _descriptor.FileDescriptor

class DescribeRequest(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class AgentInfo(_message.Message):
    __slots__ = ("agent_id", "description", "framework", "framework_version", "model")
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    FRAMEWORK_FIELD_NUMBER: _ClassVar[int]
    FRAMEWORK_VERSION_FIELD_NUMBER: _ClassVar[int]
    MODEL_FIELD_NUMBER: _ClassVar[int]
    DESCRIPTION_FIELD_NUMBER: _ClassVar[int]
    agent_id: str
    framework: str
    framework_version: str
    model: str
    description: str
    def __init__(self, agent_id: str | None = ..., framework: str | None = ..., framework_version: str | None = ..., model: str | None = ..., description: str | None = ...) -> None: ...

class AnswerRequest(_message.Message):
    __slots__ = ("call_id", "question")
    CALL_ID_FIELD_NUMBER: _ClassVar[int]
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    call_id: str
    question: str
    def __init__(self, call_id: str | None = ..., question: str | None = ...) -> None: ...

class Passage(_message.Message):
    __slots__ = ("chunk_id", "doc_id", "rank", "score")
    DOC_ID_FIELD_NUMBER: _ClassVar[int]
    CHUNK_ID_FIELD_NUMBER: _ClassVar[int]
    SCORE_FIELD_NUMBER: _ClassVar[int]
    RANK_FIELD_NUMBER: _ClassVar[int]
    doc_id: str
    chunk_id: str
    score: float
    rank: int
    def __init__(self, doc_id: str | None = ..., chunk_id: str | None = ..., score: float | None = ..., rank: int | None = ...) -> None: ...

class Retrieved(_message.Message):
    __slots__ = ("passages",)
    PASSAGES_FIELD_NUMBER: _ClassVar[int]
    passages: _containers.RepeatedCompositeFieldContainer[Passage]
    def __init__(self, passages: _Iterable[Passage | _Mapping] | None = ...) -> None: ...

class TextDelta(_message.Message):
    __slots__ = ("text",)
    TEXT_FIELD_NUMBER: _ClassVar[int]
    text: str
    def __init__(self, text: str | None = ...) -> None: ...

class Final(_message.Message):
    __slots__ = ("completion_tokens", "model_calls", "notes", "prompt_tokens", "text")
    class NotesEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: str
        def __init__(self, key: str | None = ..., value: str | None = ...) -> None: ...
    TEXT_FIELD_NUMBER: _ClassVar[int]
    PROMPT_TOKENS_FIELD_NUMBER: _ClassVar[int]
    COMPLETION_TOKENS_FIELD_NUMBER: _ClassVar[int]
    MODEL_CALLS_FIELD_NUMBER: _ClassVar[int]
    NOTES_FIELD_NUMBER: _ClassVar[int]
    text: str
    prompt_tokens: int
    completion_tokens: int
    model_calls: int
    notes: _containers.ScalarMap[str, str]
    def __init__(self, text: str | None = ..., prompt_tokens: int | None = ..., completion_tokens: int | None = ..., model_calls: int | None = ..., notes: _Mapping[str, str] | None = ...) -> None: ...

class AnswerEvent(_message.Message):
    __slots__ = ("delta", "final", "retrieved")
    RETRIEVED_FIELD_NUMBER: _ClassVar[int]
    DELTA_FIELD_NUMBER: _ClassVar[int]
    FINAL_FIELD_NUMBER: _ClassVar[int]
    retrieved: Retrieved
    delta: TextDelta
    final: Final
    def __init__(self, retrieved: Retrieved | _Mapping | None = ..., delta: TextDelta | _Mapping | None = ..., final: Final | _Mapping | None = ...) -> None: ...

class ListAgentsRequest(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class ListAgentsResponse(_message.Message):
    __slots__ = ("agents",)
    AGENTS_FIELD_NUMBER: _ClassVar[int]
    agents: _containers.RepeatedCompositeFieldContainer[AgentStatus]
    def __init__(self, agents: _Iterable[AgentStatus | _Mapping] | None = ...) -> None: ...

class AgentStatus(_message.Message):
    __slots__ = ("available", "in_flight", "info")
    INFO_FIELD_NUMBER: _ClassVar[int]
    AVAILABLE_FIELD_NUMBER: _ClassVar[int]
    IN_FLIGHT_FIELD_NUMBER: _ClassVar[int]
    info: AgentInfo
    available: bool
    in_flight: int
    def __init__(self, info: AgentInfo | _Mapping | None = ..., available: bool | None = ..., in_flight: int | None = ...) -> None: ...

class AskRequest(_message.Message):
    __slots__ = ("agent_id", "question", "question_ref", "run_label")
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    RUN_LABEL_FIELD_NUMBER: _ClassVar[int]
    QUESTION_REF_FIELD_NUMBER: _ClassVar[int]
    question: str
    agent_id: str
    run_label: str
    question_ref: str
    def __init__(self, question: str | None = ..., agent_id: str | None = ..., run_label: str | None = ..., question_ref: str | None = ...) -> None: ...

class CompareRequest(_message.Message):
    __slots__ = ("agent_ids", "question", "question_ref", "run_label")
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    AGENT_IDS_FIELD_NUMBER: _ClassVar[int]
    RUN_LABEL_FIELD_NUMBER: _ClassVar[int]
    QUESTION_REF_FIELD_NUMBER: _ClassVar[int]
    question: str
    agent_ids: _containers.RepeatedScalarFieldContainer[str]
    run_label: str
    question_ref: str
    def __init__(self, question: str | None = ..., agent_ids: _Iterable[str] | None = ..., run_label: str | None = ..., question_ref: str | None = ...) -> None: ...

class CallStarted(_message.Message):
    __slots__ = ("run_id",)
    RUN_ID_FIELD_NUMBER: _ClassVar[int]
    run_id: str
    def __init__(self, run_id: str | None = ...) -> None: ...

class CallResult(_message.Message):
    __slots__ = ("error", "final", "first_token_ms", "latency_ms", "queue_ms", "status")
    FINAL_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    LATENCY_MS_FIELD_NUMBER: _ClassVar[int]
    FIRST_TOKEN_MS_FIELD_NUMBER: _ClassVar[int]
    QUEUE_MS_FIELD_NUMBER: _ClassVar[int]
    final: Final
    status: str
    error: str
    latency_ms: int
    first_token_ms: int
    queue_ms: int
    def __init__(self, final: Final | _Mapping | None = ..., status: str | None = ..., error: str | None = ..., latency_ms: int | None = ..., first_token_ms: int | None = ..., queue_ms: int | None = ...) -> None: ...

class AskEvent(_message.Message):
    __slots__ = ("agent_id", "call_id", "delta", "result", "retrieved", "started")
    CALL_ID_FIELD_NUMBER: _ClassVar[int]
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    STARTED_FIELD_NUMBER: _ClassVar[int]
    RETRIEVED_FIELD_NUMBER: _ClassVar[int]
    DELTA_FIELD_NUMBER: _ClassVar[int]
    RESULT_FIELD_NUMBER: _ClassVar[int]
    call_id: str
    agent_id: str
    started: CallStarted
    retrieved: Retrieved
    delta: TextDelta
    result: CallResult
    def __init__(self, call_id: str | None = ..., agent_id: str | None = ..., started: CallStarted | _Mapping | None = ..., retrieved: Retrieved | _Mapping | None = ..., delta: TextDelta | _Mapping | None = ..., result: CallResult | _Mapping | None = ...) -> None: ...
