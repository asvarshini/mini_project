from pydantic import BaseModel, Field, ConfigDict


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    application_id: str = Field(min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=150)


class ApplicationResponse(ApplicationCreate):
    created: bool
