import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Self

import pytest
from pydantic import ValidationError

from vibe_trader.fetch import Bar, save
from vibe_trader.selector.contracts import (
    DataRequirements,
    Parameters,
    Registry,
    SelectionRequest,
    SelectionResult,
    Status,
    StockEvaluation,
    StockStrategy,
    StrategyContext,
    StrategyMetadata,
    StrategyResult,
)
from vibe_trader.selector.engine import run
from vibe_trader.selector.examples import examples

DAY: date = date(2026, 12, 28)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path: Path = tmp_path / "prices.sqlite3"
    for day in (23, 24, 28, 29):
        rows: list[Bar] = []
        for symbol in ("B", "A", "C", "NEW"):
            if symbol == "NEW" and day < 28:
                continue
            price: float = 10 if day < 28 else (8 if symbol == "C" else 12)
            rows.append(
                Bar(symbol, f"2026-12-{day}", price, price + 1, price - 1, price, 20)
            )
        save(path, "massive_adjusted", rows)
    save(path, "alpha_demo_raw", [Bar("OTHER", str(DAY), 2, 2, 2, 2, 1)])
    return path


def request(name: str) -> SelectionRequest:
    return SelectionRequest(
        strategy_id=name,
        strategy_version="1.0.0",
        as_of=DAY,
        parameters={"lookback": 2},
    )


@pytest.mark.parametrize(
    "name,expected,score",
    [
        ("momentum", ("A", "B"), 0.2),
        ("breakout", ("A", "B"), 12 / 11 - 1),
        ("mean_reversion", ("C",), 0.2),
    ],
)
def test_examples(db: Path, name: str, expected: tuple[str, ...], score: float) -> None:
    result: SelectionResult = run(db, examples(), request(name))
    assert result.selected == expected
    rows: dict[str, StockEvaluation] = {r.symbol: r for r in result.evaluations}
    assert set(rows) == {"A", "B", "C", "NEW"}
    assert rows["NEW"].status == Status.INSUFFICIENT_DATA
    assert rows[expected[0]].score == pytest.approx(score)
    with closing(sqlite3.connect(db)) as conn:
        payload: str = conn.execute("SELECT payload FROM selection_runs").fetchone()[0]
        assert SelectionResult.model_validate_json(payload) == result


class Custom(StockStrategy[Parameters]):
    metadata: StrategyMetadata = StrategyMetadata(
        id="custom", version="1", description="Test"
    )
    parameters: type[Parameters] = Parameters

    def requirements(self: Self, params: Parameters) -> DataRequirements:
        return DataRequirements(lookback=2, fields=("volume",))

    def evaluate(
        self: Self, context: StrategyContext, params: Parameters
    ) -> StrategyResult:
        assert list(context.market_data) == ["volume"]
        assert list(context.market_data["volume"].index) == [date(2026, 12, 24), DAY]
        return tuple(
            StockEvaluation(symbol=s, status=Status.ELIGIBLE, score=1, reason="test")
            for s in context.universe
        )


def test_custom_plugin(db: Path) -> None:
    registry: Registry = Registry()
    registry.register(Custom())
    with pytest.raises(ValueError, match="Already registered"):
        registry.register(Custom())
    req: SelectionRequest = SelectionRequest(
        strategy_id="custom",
        strategy_version="1",
        as_of=DAY,
        universe=("C", "B", "A"),
        pins=("C",),
        top_k=2,
    )
    result: SelectionResult = run(db, registry, req)
    assert result.selected == ("C", "A")
    assert result.snapshot_id == run(db, registry, req).snapshot_id


class Broken(Custom):
    def evaluate(
        self: Self, context: StrategyContext, params: Parameters
    ) -> StrategyResult:
        return ()


def test_invalid_results_not_saved(db: Path) -> None:
    registry: Registry = Registry()
    registry.register(Broken())
    with pytest.raises(ValueError, match="one evaluation"):
        run(
            db,
            registry,
            SelectionRequest(strategy_id="custom", strategy_version="1", as_of=DAY),
        )
    with closing(sqlite3.connect(db)) as conn:
        assert not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='selection_runs'"
        ).fetchone()
    with pytest.raises(ValidationError):
        StockEvaluation(
            symbol="A", status=Status.ELIGIBLE, score=float("nan"), reason="test"
        )


def test_validation(db: Path) -> None:
    req: SelectionRequest = request("momentum")
    with pytest.raises(ValueError, match="Missing market sessions"):
        run(db, examples(), req.model_copy(update={"parameters": {"lookback": 5}}))
    with pytest.raises(ValidationError):
        run(db, examples(), req.model_copy(update={"parameters": {"typo": 2}}))
    with pytest.raises(ValueError, match="Unknown strategy"):
        run(db, examples(), request("unknown"))
