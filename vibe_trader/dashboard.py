"""Local end-of-day market dashboard."""

import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing, suppress
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import uvicorn
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from vibe_trader.fetch import Bar, massive, save
from vibe_trader.selector.contracts import (
    Registry,
    SelectionRequest,
    SelectionResult,
    Status,
    StockEvaluation,
    StrategyMetadata,
)
from vibe_trader.selector.engine import run
from vibe_trader.selector.examples import examples
from vibe_trader.sessions import prior_session

STRATEGIES: Registry = examples()

DB: Path = Path("data/market.sqlite3")
STATIC: Path = Path(__file__).resolve().parents[1] / "web" / "dist"


def sync_recent(now: datetime) -> None:
    key: str | None = os.getenv("MASSIVE_API_KEY") or dotenv_values(
        ".env", interpolate=False
    ).get("MASSIVE_API_KEY")
    if not key:
        return
    # Wait until after the extended session to request the daily summary.
    day: date = prior_session(now.date() + timedelta(days=int(now.hour >= 21)))
    with httpx.Client(timeout=30, trust_env=False) as client:
        for session in (prior_session(day), day):
            if DB.is_file():
                with closing(connect()) as db:
                    if db.execute(
                        "SELECT 1 FROM daily_bars WHERE source='massive_adjusted' "
                        "AND session=? LIMIT 1",
                        (session.isoformat(),),
                    ).fetchone():
                        continue
            bars: list[Bar] = massive(client, session, key)
            save(DB, "massive_adjusted", bars)


async def update_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(
                sync_recent, datetime.now(ZoneInfo("America/New_York"))
            )
        except Exception as exc:
            logging.warning(
                "Daily refresh failed (%s). Retrying in 30 minutes.", type(exc).__name__
            )
        await asyncio.sleep(1800)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    # Start the price refresh loop on startup and cancel it on shutdown.
    task: asyncio.Task[None] = asyncio.create_task(update_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app: FastAPI = FastAPI(
    lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


def connect() -> sqlite3.Connection:
    if not DB.is_file():
        raise HTTPException(503, "Import a Massive daily summary first.")
    db: sqlite3.Connection = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db


@app.get("/api/market")
def market() -> dict[str, object]:
    with closing(connect()) as db:
        latest: str | None = db.execute(
            "SELECT MAX(session) FROM daily_bars WHERE source='massive_adjusted'"
        ).fetchone()[0]
        if not latest:
            raise HTTPException(503, "Import a Massive daily summary first.")
        previous: str = prior_session(date.fromisoformat(latest)).isoformat()
        rows: list[dict[str, object]] = [
            dict(row)
            for row in db.execute(
                """
            SELECT a.symbol, a.close, a.volume, b.close AS previous
            FROM daily_bars a LEFT JOIN daily_bars b
            ON a.symbol=b.symbol AND a.source=b.source AND b.session=?
            WHERE a.session=? AND a.source='massive_adjusted'
            ORDER BY a.volume*a.close DESC, a.symbol
            """,
                (previous, latest),
            )
        ]
    return {"session": latest, "rows": rows}


@app.get("/api/bars")
def history(
    symbol: str = Query(min_length=1, max_length=50)
) -> list[dict[str, object]]:
    with closing(connect()) as db:
        return [
            dict(row)
            for row in db.execute(
                """
            SELECT session,open,high,low,close,volume FROM daily_bars
            WHERE source='massive_adjusted' AND symbol=? ORDER BY session
            """,
                (symbol,),
            )
        ]


@app.get("/api/strategies")
def strategies() -> tuple[StrategyMetadata, ...]:
    return STRATEGIES.catalog()


@app.get("/api/selection")
def selection(strategy: str, version: str, session: date) -> dict[str, object]:
    if not any((m.id, m.version) == (strategy, version) for m in STRATEGIES.catalog()):
        raise HTTPException(404, "Unknown strategy version")
    request: SelectionRequest = SelectionRequest(
        strategy_id=strategy, strategy_version=version, as_of=session, top_k=30
    )
    try:
        result: SelectionResult = run(DB, STRATEGIES, request, persist=False)
    except ValueError as exc:
        if str(exc).startswith("Missing market sessions"):
            raise HTTPException(
                422, "Missing daily history for this strategy."
            ) from exc
        raise HTTPException(422, "Strategy could not evaluate this session.") from exc
    lookup: dict[str, StockEvaluation] = {r.symbol: r for r in result.evaluations}
    return {
        "picks": [lookup[symbol] for symbol in result.selected],
        "eligible": sum(r.status == Status.ELIGIBLE for r in result.evaluations),
        "evaluated": len(result.evaluations),
        "parameters": result.request.parameters,
    }


app.mount("/", StaticFiles(directory=STATIC, html=True, check_dir=False))

if __name__ == "__main__":
    if not (STATIC / "index.html").exists():
        raise SystemExit("Build the dashboard with npm --prefix web run build")
    uvicorn.run(app, host="127.0.0.1", port=8765)
