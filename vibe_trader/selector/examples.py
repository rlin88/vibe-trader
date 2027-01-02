"""Illustrative selection rules, with returns expressed as fractions."""

from __future__ import annotations

import math
from typing import Self

import pandas as pd
from pydantic import Field

from .contracts import (
    DataRequirements,
    Parameters,
    Registry,
    Status,
    StockEvaluation,
    StockStrategy,
    StrategyContext,
    StrategyMetadata,
    StrategyResult,
)


class Window(Parameters):
    lookback: int = Field(default=10, ge=1, le=999)
    threshold: float = 0.0


def evaluate_scores(
    context: StrategyContext, scores: pd.Series[float], threshold: float, metric: str
) -> StrategyResult:
    results: list[StockEvaluation] = []
    for symbol in context.universe:
        score: float = float(scores[symbol])
        if not math.isfinite(score):
            results.append(
                StockEvaluation(
                    symbol=symbol,
                    status=Status.INSUFFICIENT_DATA,
                    reason="Missing required daily bars",
                )
            )
            continue
        passed: bool = score > threshold
        comparison: str = ">" if passed else "<="
        results.append(
            StockEvaluation(
                symbol=symbol,
                status=Status.ELIGIBLE if passed else Status.REJECTED,
                score=score,
                metrics={metric: score},
                reason=f"{metric}: {score:.2%} {comparison} {threshold:.2%}",
            )
        )
    return tuple(results)


class Momentum(StockStrategy[Window]):
    metadata: StrategyMetadata = StrategyMetadata(
        id="momentum",
        version="1.0.0",
        description=(
            "Ranks symbols by how much their closing "
            "price rose over the lookback period."
        ),
        score_label="Return",
        score_format="percent",
    )
    parameters: type[Window] = Window

    def requirements(self: Self, params: Window) -> DataRequirements:
        return DataRequirements(lookback=params.lookback + 1, fields=("close",))

    def evaluate(
        self: Self, context: StrategyContext, params: Window
    ) -> StrategyResult:
        close: pd.DataFrame = context.market_data["close"]
        scores: pd.Series[float] = close.iloc[-1] / close.iloc[0] - 1
        return evaluate_scores(context, scores, params.threshold, "return")


class Breakout(StockStrategy[Window]):
    metadata: StrategyMetadata = StrategyMetadata(
        id="breakout",
        version="1.0.0",
        description=("Finds closes above the highest price of the preceding sessions."),
        score_label="Above high",
        score_format="percent",
    )
    parameters: type[Window] = Window

    def requirements(self: Self, params: Window) -> DataRequirements:
        return DataRequirements(lookback=params.lookback + 1, fields=("close", "high"))

    def evaluate(
        self: Self, context: StrategyContext, params: Window
    ) -> StrategyResult:
        high: pd.Series[float] = context.market_data["high"].iloc[:-1].max(skipna=False)
        scores: pd.Series[float] = context.market_data["close"].iloc[-1] / high - 1
        return evaluate_scores(context, scores, params.threshold, "breakout")


class MeanReversion(StockStrategy[Window]):
    metadata: StrategyMetadata = StrategyMetadata(
        id="mean_reversion",
        version="1.0.0",
        description=(
            "Finds prices below their previous average "
            "close. Larger discounts rank first."
        ),
        score_label="Discount",
        score_format="percent",
    )
    parameters: type[Window] = Window

    def requirements(self: Self, params: Window) -> DataRequirements:
        return DataRequirements(lookback=params.lookback + 1, fields=("close",))

    def evaluate(
        self: Self, context: StrategyContext, params: Window
    ) -> StrategyResult:
        close: pd.DataFrame = context.market_data["close"]
        scores: pd.Series[float] = 1 - close.iloc[-1] / close.iloc[:-1].mean(
            skipna=False
        )
        return evaluate_scores(context, scores, params.threshold, "discount")


def examples() -> Registry:
    registry: Registry = Registry()
    registry.register(Momentum())
    registry.register(Breakout())
    registry.register(MeanReversion())
    return registry
