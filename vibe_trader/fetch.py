"""Fetch US daily bars into a local SQLite cache."""

import argparse
import math
import os
import sqlite3
from contextlib import closing
from dataclasses import astuple, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import NotRequired, Self, TypedDict
from zoneinfo import ZoneInfo

import httpx
from dotenv import dotenv_values

StockRow = TypedDict(
    "StockRow",
    {"T": str, "t": int, "o": float, "h": float, "l": float, "c": float, "v": float},
)


class Summary(TypedDict):
    status: str
    adjusted: bool
    resultsCount: int
    results: list[StockRow]
    next_url: NotRequired[str]


DemoResponse = TypedDict(
    "DemoResponse",
    {
        "Meta Data": dict[str, str],
        "Time Series (Daily)": dict[str, dict[str, str]],
    },
)


@dataclass(frozen=True)
class Bar:
    symbol: str
    session: str
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self: Self) -> None:
        prices: tuple[float, ...] = self.open, self.high, self.low, self.close
        if not self.symbol.strip() or not all(
            map(math.isfinite, (*prices, self.volume))
        ):
            raise ValueError("Invalid daily bar")
        if (
            self.low <= 0
            or self.low != min(prices)
            or self.high != max(prices)
            or self.volume < 0
        ):
            raise ValueError(f"Inconsistent prices or volume for {self.symbol}")


def massive(client: httpx.Client, session: date, key: str | None) -> list[Bar]:
    if not key:
        raise ValueError("Set MASSIVE_API_KEY in the environment or project .env")
    response: httpx.Response = client.get(
        f"https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/{session}",
        params={"adjusted": "true", "include_otc": "false"},
        headers={"Authorization": f"Bearer {key}"},
    )
    response.raise_for_status()
    payload: Summary = response.json()
    rows: list[StockRow] = payload.get("results", [])
    if payload.get("status") != "OK" or payload.get("adjusted") is not True:
        raise ValueError("Expected a successful split-adjusted response")
    if not rows:
        raise ValueError(
            "No bars available. Check the trading date and publication time."
        )
    if payload.get("resultsCount") != len(rows) or payload.get("next_url"):
        raise ValueError("Incomplete daily response")
    bars: list[Bar] = []
    for row in rows:
        if (
            datetime.fromtimestamp(row["t"] / 1000, ZoneInfo("America/New_York")).date()
            != session
        ):
            raise ValueError("Unexpected trading date")
        bars.append(
            Bar(
                row["T"],
                session.isoformat(),
                row["o"],
                row["h"],
                row["l"],
                row["c"],
                row["v"],
            )
        )
    if len({b.symbol for b in bars}) != len(bars):
        raise ValueError("Duplicate symbol in daily response")
    return bars


def demo(client: httpx.Client) -> list[Bar]:
    response: httpx.Response = client.get(
        "https://www.alphavantage.co/query",
        params={"function": "TIME_SERIES_DAILY", "symbol": "IBM", "apikey": "demo"},
    )
    response.raise_for_status()
    payload: DemoResponse = response.json()
    if payload["Meta Data"]["2. Symbol"] != "IBM" or not payload["Time Series (Daily)"]:
        raise ValueError("Unexpected IBM demo response")
    fields: tuple[str, ...] = ("1. open", "2. high", "3. low", "4. close", "5. volume")
    return [
        Bar(
            "IBM", date.fromisoformat(day).isoformat(), *(float(row[k]) for k in fields)
        )
        for day, row in payload["Time Series (Daily)"].items()
    ]


def save(path: Path, source: str, bars: list[Bar]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    now: str = datetime.now(UTC).isoformat()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS daily_bars (
            source TEXT, symbol TEXT, session TEXT, open REAL, high REAL,
            low REAL, close REAL, volume REAL, fetched_utc TEXT,
            PRIMARY KEY(source, symbol, session))""")
        if source == "massive_adjusted":
            db.execute(
                "DELETE FROM daily_bars WHERE source=? AND session=?",
                (source, bars[0].session),
            )
        db.executemany(
            "INSERT OR REPLACE INTO daily_bars VALUES (?,?,?,?,?,?,?,?,?)",
            ((source, *astuple(b), now) for b in bars),
        )


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    mode: argparse._MutuallyExclusiveGroup = parser.add_mutually_exclusive_group(
        required=True
    )
    mode.add_argument(
        "--date", type=date.fromisoformat, help="Massive US session YYYY-MM-DD"
    )
    mode.add_argument(
        "--demo", action="store_true", help="Alpha Vantage IBM daily sample"
    )
    parser.add_argument("--db", type=Path, default=Path("data/market.sqlite3"))
    args: argparse.Namespace = parser.parse_args()
    source: str
    bars: list[Bar]
    try:
        with httpx.Client(timeout=30, trust_env=False) as client:
            if args.demo:
                source, bars = "alpha_demo_raw", demo(client)
            else:
                key: str | None = os.getenv("MASSIVE_API_KEY") or dotenv_values(
                    ".env", interpolate=False
                ).get("MASSIVE_API_KEY")
                source, bars = "massive_adjusted", massive(client, args.date, key)
        save(args.db, source, bars)
    except httpx.HTTPStatusError as exc:
        parser.exit(
            1,
            f"Provider HTTP {exc.response.status_code}. Check access and quota.\n",
        )
    except (
        httpx.RequestError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
    ) as exc:
        parser.exit(1, f"Request or response error ({type(exc).__name__}).\n")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")
    latest: Bar = max(bars, key=lambda b: b.session)
    print(
        f"{source}: {len(bars)} bars, {len({b.symbol for b in bars})} symbols "
        f"saved to {args.db}"
    )
    print(
        f"{latest.session} {latest.symbol} close {latest.close} "
        f"volume {latest.volume:g}"
    )


if __name__ == "__main__":
    main()
