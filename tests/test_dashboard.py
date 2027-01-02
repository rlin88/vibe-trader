import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vibe_trader import dashboard
from vibe_trader.fetch import Bar, save
from vibe_trader.sessions import prior_session


def test_dashboard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db: Path = tmp_path / "test.db"
    monkeypatch.setattr(dashboard, "DB", db)
    client: TestClient = TestClient(dashboard.app, base_url="http://localhost")
    assert client.get("/api/market").status_code == 503
    save(db, "alpha_demo_raw", [Bar("IBM", "2026-12-31", 10, 11, 9, 10, 50)])
    assert client.get("/api/market").status_code == 503
    for day in ("2026-12-24", "2026-12-28"):
        save(db, "massive_adjusted", [Bar("ABC", day, 11, 12, 10, 12, 50)])
    data: dict[str, object] = client.get("/api/market").json()
    assert data == {
        "session": "2026-12-28",
        "rows": [{"symbol": "ABC", "previous": 12, "close": 12, "volume": 50}],
    }
    assert len(client.get("/api/bars?symbol=ABC").json()) == 2
    assert client.get("/api/bars?symbol=IBM").json() == []
    save(db, "massive_adjusted", [Bar("ABC", "2026-12-30", 10, 11, 9, 10, 50)])
    assert client.get("/api/market").json()["rows"][0]["previous"] is None


def test_sync_skips_cached_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dashboard, "DB", tmp_path / "test.db")
    monkeypatch.setenv("MASSIVE_API_KEY", "fake")
    days: list[date] = []

    def fake(client: object, day: date, key: str) -> list[Bar]:
        days.append(day)
        return [Bar("XYZ", str(day), 11, 12, 10, 12, 50)]

    monkeypatch.setattr(dashboard, "massive", fake)
    for _ in range(2):
        dashboard.sync_recent(datetime(2027, 1, 1, 12))
    assert days == [date(2026, 12, 30), date(2026, 12, 31)]


def test_selection_preview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db: Path = tmp_path / "market.db"
    monkeypatch.setattr(dashboard, "DB", db)
    client: TestClient = TestClient(dashboard.app, base_url="http://localhost")
    catalog: list[dict[str, str]] = client.get("/api/strategies").json()
    assert {s["id"] for s in catalog} >= {"momentum", "breakout", "mean_reversion"}
    day: date = date(2026, 12, 31)
    params: dict[str, str] = {
        "session": str(day),
        "strategy": "momentum",
        "version": "1.0.0",
    }
    for i in range(11):
        save(
            db,
            "massive_adjusted",
            [
                Bar("ABC", str(day), 10, 12, 9, 12 if not i else 10, 100),
                Bar("XYZ", str(day), 10, 12, 9, 9 if not i else 10, 100),
            ],
        )
        if i == 0:
            assert client.get("/api/selection", params=params).status_code == 422
        day = prior_session(day)
    data: dict[str, object] = client.get("/api/selection", params=params).json()
    assert data["evaluated"] == 2 and data["eligible"] == 1
    assert data["picks"] == [
        {
            "symbol": "ABC",
            "score": pytest.approx(0.2),
            "reason": "return: 20.00% > 0.00%",
            "status": "eligible",
            "metrics": {"return": pytest.approx(0.2)},
        }
    ]
    assert (
        client.get("/api/selection", params=params | {"version": "0"}).status_code
        == 404
    )
    with closing(sqlite3.connect(db)) as conn:
        assert not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='selection_runs'"
        ).fetchone()
