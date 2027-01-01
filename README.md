# vibe-trader
Use this trader so you can become a vibe trader

See the [design document](DESIGN.md) for architecture decisions and open questions.

## License

Vibe Trader is closed-source, proprietary software. All rights reserved.
See the [proprietary notice](LICENSE).

## Backend daily prices

Run from the repository root with uv. Use a completed US trading date within your plan's history. Set MASSIVE_API_KEY in the environment or in the ignored local .env file using a personal [Massive](https://massive.com/dashboard/api-keys) key.

```sh
uv sync --locked
uv run python -m vibe_trader.fetch --date 2026-12-30
```

Each run fetches one split-adjusted US daily summary excluding OTC. Respect the free plan's five calls per minute. A successful refresh replaces that session in the SQLite daily_bars table. The feed can include ETFs and other listed instruments. Common-stock classification is a separate step.

For a credential-free network check, run `uv run python -m vibe_trader.fetch --demo`. This saves Alpha Vantage's raw IBM demo bars under a separate source. Both modes use data/market.sqlite3 unless you pass `--db PATH`. Run offline tests with `uv run python -m pytest`.

## Python development

After `uv sync --locked`, run `uv run pre-commit install` once per clone.
Use `uv run pre-commit run --all-files` to run the checks manually.
Every commit runs isort, Black, Flake8, strict mypy and offline pytest.
If formatting changes files, review and stage the intended changes before retrying.
Follow the [Python skill](.agents/skills/vibe-python/SKILL.md) for explicit type annotations.
