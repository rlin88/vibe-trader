import sqlite3
from datetime import date
from pathlib import Path

import httpx
import pytest

from vibe_trader.fetch import Bar, massive, save

DAY: date = date(2026, 12, 31)
type Row = dict[str, str | int]
ROW: Row = {"T": "IBM", "t": 1798693200000, "o": 10, "h": 13, "l": 9, "c": 11, "v": 300}


def fetch(rows: list[Row], status: int = 200, **overrides: object) -> list[Bar]:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer fake"
        assert request.url.path.endswith("/stocks/2026-12-31")
        assert request.url.params["include_otc"] == "false"
        payload: dict[str, object] = {
            "status": "OK",
            "adjusted": True,
            "resultsCount": len(rows),
            "results": rows,
        }
        return httpx.Response(status, json=payload | overrides)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        return massive(client, DAY, "fake")


def test_refresh(tmp_path: Path) -> None:
    path: Path = tmp_path / "bars.db"
    save(path, "massive_adjusted", fetch([ROW, ROW | {"T": "AAPL"}]))
    save(path, "massive_adjusted", fetch([ROW | {"c": 12}]))
    db: sqlite3.Connection = sqlite3.connect(path)
    assert db.execute("SELECT symbol,close FROM daily_bars").fetchall() == [("IBM", 12)]
    db.close()


@pytest.mark.parametrize(
    "rows,options",
    [
        ([], {}),
        ([ROW, ROW], {}),
        ([ROW], {"resultsCount": 2}),
        ([ROW], {"adjusted": False}),
        ([ROW | {"t": 0}], {}),
        ([ROW | {"c": 14}], {}),
        ([ROW | {"v": -1}], {}),
    ],
)
def test_invalid(rows: list[Row], options: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        fetch(rows, **options)


def test_quota() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        fetch([], 429)


def test_missing_key() -> None:
    with pytest.raises(ValueError, match="MASSIVE_API_KEY"):
        with httpx.Client(trust_env=False) as client:
            massive(client, DAY, None)


def test_session_end_after_utc_midnight() -> None:
    # January 1 at 01:00 UTC is still December 31 in New York.
    assert fetch([ROW | {"t": 1798765200000}])[0].session == "2026-12-31"
