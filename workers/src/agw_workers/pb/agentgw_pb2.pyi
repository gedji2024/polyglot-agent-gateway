from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class DescribeRequest(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class AgentInfo(_message.Message):
    __slots__ = ("agent_id", "framework", "framework_version", "model", "description")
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
    def __init__(self, agent_id: _Optional[str] = ..., framework: _Optional[str] = ..., framework_version: _Optional[str] = ..., model: _Optional[str] = ..., description: _Optional[str] = ...) -> None: ...

class AnswerRequest(_message.Message):
    __slots__ = ("call_id", "question")
    CALL_ID_FIELD_NUMBER: _ClassVar[int]
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    call_id: str
    question: str
    def __init__(self, call_id: _Optional[str] = ..., question: _Optional[str] = ...) -> None: ...

class Passage(_message.Message):
    __slots__ = ("doc_id", "chunk_id", "score", "rank")
    DOC_ID_FIELD_NUMBER: _ClassVar[int]
    CHUNK_ID_FIELD_NUMBER: _ClassVar[int]
    SCORE_FIELD_NUMBER: _ClassVar[int]
    RANK_FIELD_NUMBER: _ClassVar[int]
    doc_id: str
    chunk_id: str
    score: float
    rank: int
    def __init__(self, doc_id: _Optional[str] = ..., chunk_id: _Optional[str] = ..., score: _Optional[float] = ..., rank: _Optional[int] = ...) -> None: ...

class Retrieved(_message.Message):
    __slots__ = ("passages",)
    PASSAGES_FIELD_NUMBER: _ClassVar[int]
    passages: _containers.RepeatedCompositeFieldContainer[Passage]
    def __init__(self, passages: _Optional[_Iterable[_Union[Passage, _Mapping]]] = ...) -> None: ...

class TextDelta(_message.Message):
    __slots__ = ("text",)
    TEXT_FIELD_NUMBER: _ClassVar[int]
    text: str
    def __init__(self, text: _Optional[str] = ...) -> None: ...

class Final(_message.Message):
    __slots__ = ("text", "prompt_tokens", "completion_tokens", "model_calls", "notes")
    class NotesEntry(_message.Message):
        __slots__ = ("key", "value")
        KEY_FIELD_NUMBER: _ClassVar[int]
        VALUE_FIELD_NUMBER: _ClassVar[int]
        key: str
        value: str
        def __init__(self, key: _Optional[str] = ..., value: _Optional[str] = ...) -> None: ...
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
    def __init__(self, text: _Optional[str] = ..., prompt_tokens: _Optional[int] = ..., completion_tokens: _Optional[int] = ..., model_calls: _Optional[int] = ..., notes: _Optional[_Mapping[str, str]] = ...) -> None: ...

class AnswerEvent(_message.Message):
    __slots__ = ("retrieved", "delta", "final")
    RETRIEVED_FIELD_NUMBER: _ClassVar[int]
    DELTA_FIELD_NUMBER: _ClassVar[int]
    FINAL_FIELD_NUMBER: _ClassVar[int]
    retrieved: Retrieved
    delta: TextDelta
    final: Final
    def __init__(self, retrieved: _Optional[_Union[Retrieved, _Mapping]] = ..., delta: _Optional[_Union[TextDelta, _Mapping]] = ..., final: _Optional[_Union[Final, _Mapping]] = ...) -> None: ...

class ListAgentsRequest(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class ListAgentsResponse(_message.Message):
    __slots__ = ("agents",)
    AGENTS_FIELD_NUMBER: _ClassVar[int]
    agents: _containers.RepeatedCompositeFieldContainer[AgentStatus]
    def __init__(self, agents: _Optional[_Iterable[_Union[AgentStatus, _Mapping]]] = ...) -> None: ...

class AgentStatus(_message.Message):
    __slots__ = ("info", "available", "in_flight")
    INFO_FIELD_NUMBER: _ClassVar[int]
    AVAILABLE_FIELD_NUMBER: _ClassVar[int]
    IN_FLIGHT_FIELD_NUMBER: _ClassVar[int]
    info: AgentInfo
    available: bool
    in_flight: int
    def __init__(self, info: _Optional[_Union[AgentInfo, _Mapping]] = ..., available: _Optional[bool] = ..., in_flight: _Optional[int] = ...) -> None: ...

class AskRequest(_message.Message):
    __slots__ = ("question", "agent_id", "run_label", "question_ref")
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    AGENT_ID_FIELD_NUMBER: _ClassVar[int]
    RUN_LABEL_FIELD_NUMBER: _ClassVar[int]
    QUESTION_REF_FIELD_NUMBER: _ClassVar[int]
    question: str
    agent_id: str
    run_label: str
    question_ref: str
    def __init__(self, question: _Optional[str] = ..., agent_id: _Optional[str] = ..., run_label: _Optional[str] = ..., question_ref: _Optional[str] = ...) -> None: ...

class CompareRequest(_message.Message):
    __slots__ = ("question", "agent_ids", "run_label", "question_ref")
    QUESTION_FIELD_NUMBER: _ClassVar[int]
    AGENT_IDS_FIELD_NUMBER: _ClassVar[int]
    RUN_LABEL_FIELD_NUMBER: _ClassVar[int]
    QUESTION_REF_FIELD_NUMBER: _ClassVar[int]
    question: str
    agent_ids: _containers.RepeatedScalarFieldContainer[str]
    run_label: str
    question_ref: str
    def __init__(self, question: _Optional[str] = ..., agent_ids: _Optional[_Iterable[str]] = ..., run_label: _Optional[str] = ..., question_ref: _Optional[str] = ...) -> None: ...

class CallStarted(_message.Message):
    __slots__ = ("run_id",)
    RUN_ID_FIELD_NUMBER: _ClassVar[int]
    run_id: str
    def __init__(self, run_id: _Optional[str] = ...) -> None: ...

class CallResult(_message.Message):
    __slots__ = ("final", "status", "error", "latency_ms", "first_token_ms", "queue_ms")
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
    def __init__(self, final: _Optional[_Union[Final, _Mapping]] = ..., status: _Optional[str] = ..., error: _Optional[str] = ..., latency_ms: _Optional[int] = ..., first_token_ms: _Optional[int] = ..., queue_ms: _Optional[int] = ...) -> None: ...

class AskEvent(_message.Message):
    __slots__ = ("call_id", "agent_id", "started", "retrieved", "delta", "result")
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
    def __init__(self, call_id: _Optional[str] = ..., agent_id: _Optional[str] = ..., started: _Optional[_Union[CallStarted, _Mapping]] = ..., retrieved: _Optional[_Union[Retrieved, _Mapping]] = ..., delta: _Optional[_Union[TextDelta, _Mapping]] = ..., result: _Optional[_Union[CallResult, _Mapping]] = ...) -> None: ...
