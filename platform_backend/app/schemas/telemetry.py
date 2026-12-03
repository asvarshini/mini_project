from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict


class TelemetryRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: str = Field(min_length=2, max_length=100)
    service: str = Field(min_length=1, max_length=150)
    signal_type: Literal["log", "metric", "trace", "event"]
    name: str = Field(min_length=1, max_length=200)
    timestamp: datetime
    value: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    message: str | None = Field(default=None, max_length=4000)
    trace_id: str | None = Field(default=None, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)
