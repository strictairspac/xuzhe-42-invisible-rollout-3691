from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Code = Annotated[str, Field(min_length=1, max_length=36, pattern=r"^[A-Z0-9][A-Z0-9_-]*$")]
Column = Literal["door_id", "label_text", "access_code"]

# The trial table has exactly these three columns. Their order is part of the
# table's shape because wildcard reads and positional writes observe it, so a
# reorder invalidates every client's measured evidence.
COLUMN_ORDER = ("door_id", "label_text", "access_code")
ACCESS_CODE_COLUMN = "access_code"


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Door(StrictRecord):
    door_id: Code
    label_text: str = Field(min_length=1, max_length=80)
    access_code: Code


class Client(StrictRecord):
    name: Code
    read_style: Literal["star", "named"]
    read_columns: list[Column] = Field(min_length=1, max_length=3)
    write_style: Literal["positional", "named", "none"]
    write_columns: list[Column] = Field(max_length=3)

    @model_validator(mode="after")
    def validate_columns(self):
        for items in (self.read_columns, self.write_columns):
            if len(set(items)) != len(items):
                raise ValueError("a contract cannot specify a column twice")
        if self.write_style == "none":
            if self.write_columns:
                raise ValueError("read-only clients must omit write columns")
        elif not {"door_id", "label_text"}.issubset(self.write_columns):
            raise ValueError("writes require a door ID and label text")
        return self


class Consumer(StrictRecord):
    current: Client
    proposed: Client | None = None

    @model_validator(mode="after")
    def consistent_consumer(self):
        if self.proposed and self.proposed.name != self.current.name:
            raise ValueError("a consumer's proposed contract must keep its name")
        return self


class Payload(StrictRecord):
    rollout_ticket: Code
    # Optional echo of the trial-table default. The live default lives on the
    # trial table itself; when a batch states one it must agree with the table
    # it will be rehearsed against, otherwise the caller is looking at a stale
    # table and must retest.
    default_access_code: Code | None = None
    representative: Door
    consumers: list[Consumer] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def unique_consumer(self):
        if len({consumer.current.name for consumer in self.consumers}) != len(self.consumers):
            raise ValueError("consumer names must be distinct")
        return self
