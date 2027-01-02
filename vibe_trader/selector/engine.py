"""Resolve daily bars, evaluate a registered plugin and persist validated runs."""

import hashlib
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from _hashlib import HASH
from datetime import date
from pathlib import Path
from uuid import uuid4

import pandas as pd

from vibe_trader.sessions import prior_session

from .contracts import (
    Column,
    DataRequirements,
    Prepared,
    Registry,
    SelectionRequest,
    SelectionResult,
    Status,
    StockEvaluation,
    StrategyContext,
    StrategyResult,
)


def load_context(
    db: sqlite3.Connection, request: SelectionRequest, needs: DataRequirements
) -> tuple[StrategyContext, str]:
    days: list[date] = [request.as_of]
    while len(days) < needs.lookback:
        days.append(prior_session(days[-1]))
    days.reverse()
    data: pd.DataFrame = pd.read_sql_query(
        """
        SELECT session,symbol,open,high,low,close,volume FROM daily_bars
        WHERE source='massive_adjusted' AND session BETWEEN ? AND ?
        ORDER BY session,symbol
    """,
        db,
        params=(days[0].isoformat(), request.as_of.isoformat()),
    )
    data["session"] = pd.to_datetime(data["session"]).dt.date
    missing: set[date] = set(days) - set(data["session"])
    if missing:
        raise ValueError(f"Missing market sessions: {sorted(missing)}")
    latest: set[str] = set(data.loc[data["session"] == request.as_of, "symbol"])
    symbols: tuple[str, ...] = request.universe or tuple(sorted(latest))
    if (
        len(set(symbols)) != len(symbols)
        or not set(request.pins) <= set(symbols) & latest
    ):
        raise ValueError("Duplicate symbols or unavailable pins")
    frames: dict[Column, pd.DataFrame] = {}
    digest: "HASH" = hashlib.sha256()
    digest.update(repr((days, symbols, needs.fields)).encode())
    for field in needs.fields:
        frame: pd.DataFrame = data.pivot(
            index="session", columns="symbol", values=field
        )
        frames[field] = frame.reindex(index=days, columns=list(symbols))
        digest.update(frames[field].to_numpy(dtype="<f8").tobytes())
    return StrategyContext(request.as_of, symbols, frames), digest.hexdigest()


def run(
    path: Path, registry: Registry, request: SelectionRequest, *, persist: bool = True
) -> SelectionResult:
    plugin: Prepared = registry.prepare(request)
    if len(request.pins) > request.top_k or len(set(request.pins)) != len(request.pins):
        raise ValueError("Pins must be unique and fit the shortlist")
    context: StrategyContext
    snapshot: str
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        context, snapshot = load_context(db, request, plugin.requirements)
        results: StrategyResult = plugin.evaluate(context)
        by_symbol: dict[str, StockEvaluation] = {r.symbol: r for r in results}
        if len(results) != len(by_symbol) or set(by_symbol) != set(context.universe):
            raise ValueError("Expected one evaluation per requested symbol")
        eligible: list[StockEvaluation] = sorted(
            (
                r
                for r in results
                if r.status == Status.ELIGIBLE and r.symbol not in request.pins
            ),
            key=lambda r: (-(r.score or 0.0), r.symbol),
        )
        selected: tuple[str, ...] = request.pins + tuple(
            r.symbol for r in eligible[: request.top_k - len(request.pins)]
        )
        result: SelectionResult = SelectionResult(
            run_id=uuid4(),
            request=request.model_copy(
                update={"parameters": plugin.params.model_dump(mode="json")}
            ),
            snapshot_id=snapshot,
            selected=selected,
            evaluations=results,
        )
        if not persist:
            return result
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS selection_runs (
                run_id TEXT PRIMARY KEY, created_utc TEXT DEFAULT CURRENT_TIMESTAMP,
                payload TEXT NOT NULL)""")
            db.execute(
                "INSERT INTO selection_runs(run_id,payload) VALUES (?,?)",
                (str(result.run_id), result.model_dump_json()),
            )
        return result
