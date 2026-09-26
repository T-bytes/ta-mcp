"""Tool result models."""

from typing import Literal

from pydantic import BaseModel, Field


class IndicatorSummary(BaseModel):
    name: str
    display_name: str
    group: str


class IndicatorList(BaseModel):
    indicators: list[IndicatorSummary]


Timestamp = str | int | float


class IndicatorResult(BaseModel):
    outputs: dict[str, list[float | int | None]]
    lookback: int
    timestamps: list[Timestamp] | None = None


class Step(BaseModel):
    id: str = Field(description="Your name for this Step; its result is keyed by it.")
    name: str = Field(description="Indicator name, e.g. 'RSI'.")
    params: dict[str, bool | int | float | str] = Field(
        default={},
        description="Parameters by name, e.g. {'timeperiod': 14}. Omitted Parameters use "
        "TA-Lib defaults. MA Types are given by name, e.g. 'EMA'.",
    )
    input_mapping: dict[str, str] = Field(
        default={},
        description="Read another Series in place of a Default Series, e.g. "
        "{'close': 'a.real'} to read Step a's real Output.",
    )
    include: bool = Field(
        default=True,
        description="False to leave this Step out of the results, e.g. an intermediate "
        "that later Steps read.",
    )


class StepResult(BaseModel):
    name: str
    outputs: dict[str, list[float | int | None]]
    lookback: int


class BatchResult(BaseModel):
    results: dict[str, StepResult]
    timestamps: list[Timestamp] | None = None


class ParameterInfo(BaseModel):
    name: str
    type: Literal["integer", "number", "ma_type"]
    default: int | float | str
    description: str
    choices: list[str] | None = None


class OutputInfo(BaseModel):
    name: str
    flags: list[str]


class IndicatorDescription(BaseModel):
    name: str
    display_name: str
    group: str
    default_series: list[str]
    parameters: list[ParameterInfo]
    outputs: list[OutputInfo]
    lookback: int
    notes: list[str]


class IndicatorDescriptions(BaseModel):
    indicators: list[IndicatorDescription]
