"""Fetch US daily bars into a local SQLite cache."""

import argparse
import math
import os
import sqlite3
from contextlib import closing
from dataclasses import astuple, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import dotenv_values


@dataclass(frozen=True)
class Bar:
    symbol: str
    session: str
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self):
        prices = self.open, self.high, self.low, self.close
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


def massive(client, session, key):
    if not key:
        raise ValueError("Set MASSIVE_API_KEY in the environment or project .env")
    response = client.get(
        f"https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/{session}",
        params={"adjusted": "true", "include_otc": "false"},
        headers={"Authorization": f"Bearer {key}"},
    )
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("results", [])
    if payload.get("status") != "OK" or payload.get("adjusted") is not True:
        raise ValueError("Expected a successful split-adjusted response")
    if not rows:
        raise ValueError(
            "No bars available. Check the trading date and publication time."
        )
    if payload.get("resultsCount") != len(rows) or payload.get("next_url"):
        raise ValueError("Incomplete daily response")
    bars = []
    for row in rows:
        if (
            datetime.fromtimestamp(row["t"] / 1000, ZoneInfo("America/New_York")).date()
            != session
        ):
            raise ValueError("Unexpected trading date")
        bars.append(
            Bar(row["T"], session.isoformat(), *(float(row[k]) for k in "ohlcv"))
        )
    if len({b.symbol for b in bars}) != len(bars):
        raise ValueError("Duplicate symbol in daily response")
    return bars


def demo(client):
    response = client.get(
        "https://www.alphavantage.co/query",
        params={"function": "TIME_SERIES_DAILY", "symbol": "IBM", "apikey": "demo"},
    )
    response.raise_for_status()
    payload = response.json()
    if payload["Meta Data"]["2. Symbol"] != "IBM" or not payload["Time Series (Daily)"]:
        raise ValueError("Unexpected IBM demo response")
    fields = ("1. open", "2. high", "3. low", "4. close", "5. volume")
    return [
        Bar(
            "IBM", date.fromisoformat(day).isoformat(), *(float(row[k]) for k in fields)
        )
        for day, row in payload["Time Series (Daily)"].items()
    ]


def save(path, source, bars):
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).isoformat()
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--date", type=date.fromisoformat, help="Massive US session YYYY-MM-DD"
    )
    mode.add_argument(
        "--demo", action="store_true", help="Alpha Vantage IBM daily sample"
    )
    parser.add_argument("--db", type=Path, default=Path("data/market.sqlite3"))
    args = parser.parse_args()
    try:
        with httpx.Client(timeout=30, trust_env=False) as client:
            if args.demo:
                source, bars = "alpha_demo_raw", demo(client)
            else:
                key = os.getenv("MASSIVE_API_KEY") or dotenv_values(
                    ".env", interpolate=False
                ).get("MASSIVE_API_KEY")
                source, bars = "massive_adjusted", massive(client, args.date, key)
        save(args.db, source, bars)
    except httpx.HTTPStatusError as exc:
        parser.exit(
            1,
            f"Provider HTTP {exc.response.status_code}. Check access, quota and date.\n",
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
    latest = max(bars, key=lambda b: b.session)
    print(
        f"{source}: {len(bars)} bars, {len({b.symbol for b in bars})} symbols saved to {args.db}"
    )
    print(
        f"{latest.session} {latest.symbol} close {latest.close} volume {latest.volume:g}"
    )


if __name__ == "__main__":
    main()
