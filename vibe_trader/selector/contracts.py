"""Public contract for trusted, batch-oriented daily stock strategies."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import ClassVar, Literal, Self
from uuid import UUID

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

type Column = Literal["open", "high", "low", "close", "volume"]


class Parameters(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, strict=True
    )


class StrategyMetadata(Parameters):
    id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    description: str
    score_label: str = "Score"
    score_format: Literal["percent", "number"] = "number"


class DataRequirements(Parameters):
    lookback: int = Field(ge=1, le=1000)
    fields: tuple[Column, ...] = Field(min_length=1)


@dataclass(frozen=True)
class StrategyContext:
    as_of: date
    universe: tuple[str, ...]
    market_data: Mapping[Column, pd.DataFrame]


class Status(StrEnum):
    ELIGIBLE = "eligible"
    REJECTED = "rejected"
    INSUFFICIENT_DATA = "insufficient_data"
    ERROR = "error"


class StockEvaluation(Parameters):
    symbol: str
    status: Status
    score: float | None = None
    reason: str = Field(min_length=1)
    metrics: dict[str, float | str | bool | None] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_score(self: Self) -> Self:
        if self.status == Status.ELIGIBLE and self.score is None:
            raise ValueError("Eligible symbols require a finite score")
        return self


type StrategyResult = tuple[StockEvaluation, ...]


class StockStrategy[P: Parameters](ABC):
    metadata: StrategyMetadata
    parameters: type[P]

    @abstractmethod
    def requirements(self: Self, params: P) -> DataRequirements: ...

    @abstractmethod
    def evaluate(self: Self, context: StrategyContext, params: P) -> StrategyResult: ...


class SelectionRequest(Parameters):
    strategy_id: str
    strategy_version: str
    as_of: date
    parameters: dict[str, JsonValue] = Field(default_factory=dict)
    universe: tuple[str, ...] | None = Field(default=None, min_length=1)
    top_k: int = Field(default=10, ge=1)
    pins: tuple[str, ...] = ()


class SelectionResult(Parameters):
    run_id: UUID
    request: SelectionRequest
    snapshot_id: str
    selected: tuple[str, ...]
    evaluations: StrategyResult


@dataclass(frozen=True)
class Prepared:
    requirements: DataRequirements
    params: Parameters
    evaluate: Callable[[StrategyContext], StrategyResult]


class Registry:
    def __init__(self: Self) -> None:
        self._catalog: list[StrategyMetadata] = []
        self._plugins: dict[
            tuple[str, str], Callable[[dict[str, JsonValue]], Prepared]
        ] = {}

    def register[P: Parameters](self: Self, strategy: StockStrategy[P]) -> None:
        key: tuple[str, str] = (strategy.metadata.id, strategy.metadata.version)
        if key in self._plugins:
            raise ValueError(f"Already registered: {key}")

        def prepare(raw: dict[str, JsonValue]) -> Prepared:
            params: P = strategy.parameters.model_validate(raw)
            return Prepared(
                strategy.requirements(params),
                params,
                lambda context: strategy.evaluate(context, params),
            )

        self._plugins[key] = prepare
        self._catalog.append(strategy.metadata)

    def catalog(self: Self) -> tuple[StrategyMetadata, ...]:
        return tuple(self._catalog)

    def prepare(self: Self, request: SelectionRequest) -> Prepared:
        key: tuple[str, str] = (request.strategy_id, request.strategy_version)
        if key not in self._plugins:
            raise ValueError(f"Unknown strategy version: {key}")
        return self._plugins[key](request.parameters)
