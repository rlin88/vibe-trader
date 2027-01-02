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

## Local market dashboard

From the project root, install the locked dependencies and build the UI with Node.js and npm.

```sh
uv sync --locked
npm --prefix web ci
npm --prefix web run build
uv run python -m vibe_trader.dashboard
```

Open [Vibe Trader](http://127.0.0.1:8765). Press Ctrl+C in the terminal to stop it. Only the last command is needed on subsequent launches unless the UI changes.

With a Massive key configured, the server checks for missing bars for the last two completed sessions at startup and every 30 minutes. It treats a trading day as available after 9 pm New York time. For longer history, import additional dates using the backend command above. Without a key the dashboard reads existing local data.

Star symbols to save them in this browser. Select a row to inspect daily closes or candlesticks and volume. Day % compares the displayed date with the previous NYSE session. A dash indicates missing prior data. Both tabs use end-of-day data. The refresh button reloads the local database.

## Backend stock selection

Run from the project root after `uv sync --locked`. Choose a session present in the Massive database. The default 10-session lookback also needs the 10 previous trading sessions.

```sh
uv run python -m vibe_trader.selector momentum --as-of 2026-12-31 --top-k 10
uv run python -m vibe_trader.selector breakout --as-of 2026-12-31 --params '{"lookback":5,"threshold":0.02}'
uv run python -m vibe_trader.selector mean_reversion --as-of 2026-12-31 --symbols AAPL NVDA MSFT
```

These examples score trailing return, close relative to the previous window high, and discount to the previous mean close, respectively. Scores must exceed the threshold (default zero). The threshold is a fraction, so 0.02 means 2%. Use `--pins` to reserve slots regardless of strategy eligibility. Without `--symbols`, all Massive symbols on the requested date are evaluated, including ETFs. The CLI prints the shortlist and saves the complete report as JSON in SQLite's `selection_runs` table. It leaves the dashboard watchlist unchanged.

### Registering a trusted Python strategy

1. Define a validated `Parameters` subclass and implement `StockStrategy[YourParameters]` from [contracts.py](vibe_trader/selector/contracts.py). Set the versioned metadata and parameter class.
2. Declare the required OHLCV fields and total session count, including the evaluation date, in `requirements()`.
3. In `evaluate()`, read the requested DataFrames from `context.market_data`. Rows are ascending session dates, columns are symbols and missing observations are NaN. Return a tuple with exactly one StockEvaluation per requested symbol. Use a finite score for eligible symbols and an explicit status and reason for every result.
4. Call `registry.register(YourStrategy())` on a Registry before passing it to `engine.run(path, registry, request)`. For CLI access, register it in [examples()](vibe_trader/selector/examples.py). See [the plugin test](tests/test_selector.py) for a minimal independent implementation.

Plugins execute in process with application permissions. Only register trusted code. Historical runs use the current adjusted cache through the specified trading date. Subsequent revisions can change historical bars.

## Auto Selector

Choose Auto Selector beside Market monitor. Pick a strategy to preview its default settings on the displayed session. Use Top 10, 20 or 30 to change the list size. Hover over a score for the rule, click a symbol to view its chart, or star it to save it in Selected. Browser previews do not write to the CLI run history.
