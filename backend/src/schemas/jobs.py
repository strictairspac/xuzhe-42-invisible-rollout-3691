from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.domain.inputs import COLUMN_ORDER, Code, Column, Payload


class BatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=100)
    data: Payload


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_id: UUID


class TrialTableUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    columns: list[Column] = Field(default_factory=lambda: list(COLUMN_ORDER))
    default_access_code: Code

    @field_validator("columns")
    @classmethod
    def distinct_full_set(cls, value):
        if sorted(value) != sorted(COLUMN_ORDER):
            raise ValueError(
                "the trial table must order door_id, label_text and access_code exactly once"
            )
        return value


class PermitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    client: Code
    rollout_ticket: Code
