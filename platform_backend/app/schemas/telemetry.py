from datetime import datetime
from typing import Any, Literal
from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class TelemetryRecord(BaseModel):
    """Common telemetry schema with optional source-code diagnostics.

    All source-code fields are optional for backward compatibility. Records
    without these fields stay valid. Values are only stored when supplied by
    the client; nothing is inferred.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    application_id: str = Field(min_length=2, max_length=100)
    service: str = Field(min_length=1, max_length=150)
    signal_type: Literal["log", "metric", "trace", "event"]
    name: str = Field(min_length=1, max_length=200)
    timestamp: datetime
    value: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    message: str | None = Field(default=None, max_length=4000)
    trace_id: str | None = Field(default=None, max_length=128)
    span_id: str | None = Field(default=None, max_length=128)
    parent_span_id: str | None = Field(default=None, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)

    # Optional diagnostic fields (backward compatible).
    status: str | None = Field(default=None, max_length=60)
    file_path: str | None = Field(
        default=None, max_length=500,
        validation_alias=AliasChoices("file_path", "file", "source_file"),
    )
    function_name: str | None = Field(
        default=None, max_length=200,
        validation_alias=AliasChoices("function_name", "function", "method", "source_function"),
    )
    line_number: int | None = Field(
        default=None, ge=1,
        validation_alias=AliasChoices("line_number", "line", "source_line"),
    )
    exception_type: str | None = Field(
        default=None, max_length=150,
        validation_alias=AliasChoices("exception_type", "exception"),
    )
    error_code: str | None = Field(default=None, max_length=100)
    stack_trace: str | None = Field(
        default=None, max_length=20000,
        validation_alias=AliasChoices("stack_trace", "traceback", "stack"),
    )
    http_status: int | None = Field(
        default=None, ge=100, le=599,
        validation_alias=AliasChoices("http_status", "status_code", "http_code"),
    )
    endpoint: str | None = Field(
        default=None, max_length=500,
        validation_alias=AliasChoices("endpoint", "request_endpoint"),
    )
    error_message: str | None = Field(default=None, max_length=4000)
    operation: str | None = Field(default=None, max_length=200)
