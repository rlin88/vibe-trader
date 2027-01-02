# Vibe Trader design

This document is the source of truth for design decisions. Accepted decisions define the release scope. Proposed defaults guide implementation until validated. Update the relevant decision in the same change as any implementation that alters it. Record the reason and mark superseded decisions in the history. Open questions are outside the agreed scope until resolved.

## Product scope · Accepted

| Phase | Function | User-visible outcome |
| --- | --- | --- |
| MVP | US market price monitor | Browse all eligible US stocks with the freshest available prices, coverage and timestamps (005–007). |
| MVP | Stock selector | Run predefined strategies or a registered model to generate a ranked shortlist (007–008). |
| MVP | Live monitoring and alerts | Follow 10–30 selected stocks and receive automatic alerts for important events (009). |
| MVP | Model trainer and tester | Define data scope and targets, then automatically collect data, train, test and register models locally (010). |
| Next phase | Automated trading | Deferred. No order entry, execution or trading credentials required for the MVP. |

The monitor supplies both the selector and trainer. Registered models feed the selector. Only the live monitor owns streaming subscriptions. Rule-based selection works before any model is trained.

## 001 · Development environment · Accepted

Use CPython 3.13 and uv on macOS and Windows. Keep one Python package for the application and reusable research code. This assumes ordinary market monitoring and broker API calls with no sub-millisecond latency requirement. Revisit the runtime if profiling shows a bottleneck or a required broker SDK limits Python support.

- Declare dependencies in `pyproject.toml`, pin the Python minor version in `.python-version`, and commit `uv.lock`. Recreate the local `.venv` on each machine. Use any editor with that interpreter.
- Explicitly type variables, parameters and returns. Run isort, Black, Flake8, strict mypy and offline pytest before every commit via pre-commit. Ruff remains an optional additional lint check. Keep Jupyter and plotting tools in a research dependency group. Add ML dependencies only when a model needs them.
- The existing `environment.yml` specifies Python 3.10 and a Windows installation path. Retain it during migration. Inventory notebook imports, verify them against the new environment on both systems, then retire the old file. Reconsider Conda if required native packages are unavailable through uv.
- After migration, verify clean checkouts with `uv sync --locked`, `uv run pytest` and `uv run ruff check .` on both systems. Include a recorded-data smoke test that requires no credentials.

References include the [Python support schedule](https://devguide.python.org/versions/) and [uv project layout](https://docs.astral.sh/uv/concepts/projects/layout/).

## 002 · Local browser dashboard · Accepted

One user runs the app locally on macOS or Windows. Launching the Python process opens the dashboard in the default browser. Both platforms share one UI. No remote hosting, cloud database or separate desktop UI is required. Live data requires internet access. Recorded data should work offline.

The Python backend owns subscriptions and alert evaluation. Closing a tab leaves monitoring running while the process and computer remain active. Reopening the dashboard loads current state and missed alert history. Provide an explicit stop control. Sleep, shutdown and network outages interrupt live coverage. Revisit hosting only if uninterrupted monitoring becomes necessary.

Keep watchlists, rules and alert history in SQLite in the user's application data directory. Keep provider credentials in the OS credential store, accessible only to the backend. Exclude secrets from logs and browser responses.

Target standalone macOS and Windows launchers with bundled web assets. Evaluate [PyInstaller](https://pyinstaller.org/en/stable/) with separate native builds. Test launch, offline replay and restart without Python or Node installed.

## 003 · US stocks and alerts only · Accepted

The first release automatically screens the US stock market and monitors a live shortlist. It displays prices, timestamps, feed status and triggered alerts. No broker integration, order submission, paper trading or automated execution in this release. Any expansion into trading requires a separate decision.

A provider adapter normalizes events with symbol, event type, price, source, UTC event time and local receipt time in UTC. Replay uses the same format. Rules consume events and emit alerts. Registered MVP models implement the same signal interface. Keep training separate and record model and feature versions with predictions. Replay must use only information available at prediction time.

## 004 · Frontend stack · Proposed default

Use React and TypeScript built with Vite for the interactive watchlist, rule editor and alert history. The extra build step buys typed components and independent UI tests. Use Node only for frontend development and builds. Commit the frontend lockfile.

FastAPI serves the built assets and JSON endpoints for snapshots, watchlists and rules. A WebSocket pushes price changes, connection status and alerts. Bind only to 127.0.0.1, validate Host and Origin, and protect API and WebSocket access with a per-launch session. Serve all assets locally. On browser reconnect, recover from a snapshot and persisted alert IDs so gaps and duplicates are handled.

## 005 · Streaming and alert timing · Accepted goal, proposed targets

Use free sources for the first release. Coverage and source latency determine what the monitor can detect. Use bulk data for market screening (007) and subscribe to a provider stream for shortlisted symbols. Evaluate each eligible received event on arrival, even if the price crosses a threshold and returns between screen updates. For time-based rules, evaluate at the specified interval boundary.

- Batch routine price renders every 250 ms (four updates per second). Push alerts immediately and persist each trigger once. For crossing rules, rearm when the condition clears.
- Aim for 95% of alerts to appear within one second of backend receipt with the dashboard visible. Measure under representative watchlist load on both platforms. Track provider delay separately. This is an untested local target, not an exchange-to-screen guarantee.
- Show feed coverage, delay status and last event time. Use connection health and provider heartbeats where available to distinguish an outage from a quiet symbol. On sleep or feed loss, flag the gap, suppress live alerts from stale data, reconnect, resubscribe and establish a fresh baseline. Never silently label delayed quotes as live.
- Test rapid crossings, duplicate events, stale data, sleep, tab closure and reconnect with recorded streams. Verify alerts remain available after restart.

## 006 · Free data sources · Proposed defaults

Use Massive Basic for the first backend daily fetcher (007). Store split-adjusted daily bars in SQLite keyed by source, symbol and session. Keep Alpha Vantage demo data separate. The development CLI accepts an environment variable or ignored local .env file for the personal key.

Start with Alpaca Basic for stock trades and FRED for economic indicators. These are documentation-based candidates pending a live test. Recheck entitlements at setup. Never require a paid upgrade automatically.

| Source | Free access and constraints | Monitoring plan |
| --- | --- | --- |
| [Alpaca Basic](https://docs.alpaca.markets/us/v1.1/docs/about-market-data-api) | Real-time IEX only, 30 streaming symbols, 200 historical requests/minute. [Paper-only credentials](https://docs.alpaca.markets/us/docs/paper-trading) suffice. | Subscribe to [IEX trades](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data) once per watched symbol. No order endpoints. |
| [Finnhub](https://www.finnhub.io/pricing) | Personal use, 50 WebSocket symbols, 60 API calls/minute | Alternative for larger lists. Verify venue coverage and timestamps before selection. |
| [Alpha Vantage](https://www.alphavantage.co/support/api-key/) | Standard free quota of 25 requests/day for most datasets | Exclude from live polling. |
| [FRED](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) | [API key](https://fred.stlouisfed.org/docs/api/api_key.html) required. [Release dates](https://fred.stlouisfed.org/docs/api/fred/release_dates.html) do not guarantee API availability. | Fetch observations for selected series such as CPI and unemployment. |
| [BLS](https://www.bls.gov/developers/api_faqs.htm) | 25 queries/day unregistered or 500 registered. [Publication lag](https://www.bls.gov/bls/api_features.htm) possible. | Batch daily checks for labor statistics as a secondary source. |

### Stock alert semantics

Use the last eligible trade on the selected feed. Label prices and alerts with the venue. An IEX price can miss a crossing on another exchange. Even an active US stock may go seconds or longer without an IEX print. Never interpret a connected stream as proof of a fresh price. Show subscription status per symbol and apply the visible priority rules in 007 if the watchlist exceeds the cap. Avoid rotating subscriptions because gaps can hide crossings.

For polling, the best average refresh interval in seconds is 60 × requests per watchlist sweep / requests allowed per minute, before retries and headroom. At 60 requests/minute and one request per symbol, 30 stocks take 30 seconds per sweep. Label snapshots as sampled. Do not infer crossings between samples.

### Economic data schedule

Cache observations locally. Check daily and on startup when overdue. For scheduled releases with a known time, check every five minutes for the first hour after publication is expected, then hourly for the rest of the day within quota. Otherwise use daily checks. Record the observation period, first seen time and revisions separately. Alert once per new observation and label revisions distinctly.

### Validation before adoption

Measure event gaps by symbol and event-to-receipt lag separately from local alert time over a market session using active and thinly traded stocks. Test subscription rejection, rate limits and reconnect. Honor retry instructions and back off on failures. Verify economic update timing against a published release. Record results before promising any end-to-end latency.

## 007 · Market-wide automatic selection · Accepted goal, proposed implementation

Screen every eligible US stock independently of the live subscription cap. Rank candidates automatically and explain each selection. Selection never places orders.

**Universe.** Start with active US exchange-listed common stocks across all sectors and market caps. Preserve distinct share classes. Treat ADRs, ETFs, preferreds, warrants, units and OTC as separate scope choices. Refresh instrument metadata daily, cross-check against the [Nasdaq Trader directories](https://www.nasdaqtrader.com/Trader.aspx?id=symboldirdefs), exclude test issues and flag unresolved classifications. Retain dated membership and symbol mappings.

**Acquisition and cadence**

1. Build a daily baseline using [Massive Basic](https://massive.com/pricing?product=stocks) and its [daily market summary](https://massive.com/docs/rest/stocks/aggregates/daily-market-summary). One grouped request per trading date supplies market-wide price and volume bars. The free plan lists end-of-day access, five calls per minute and two years of history. Cache by session, backfill missing dates on startup and rerank after each published session.
2. Prototype intraday scans using [Alpaca historical SIP data](https://docs.alpaca.markets/us/v1.4.2/docs/market-data-faq). Free queries must end at least 15 minutes in the past. Initially target a sweep every five minutes during regular hours using completed five-minute bars, a common cutoff, batched symbols and all result pages. Allow for clock skew. Respect the shared request budget and never overlap scans. Benchmark shorter intervals and use the fastest sustainable cadence within quota, leaving room for retries. Report actual scan duration and data age separately. If unavailable, retain the daily scan and display its age.
3. Pin user-selected symbols first, then automatically fill remaining live IEX slots by rank up to the configured shortlist size (10–30) and verified subscription cap. Show rank changes and subscription status. Keep screening the rest. On promotion, establish a fresh live baseline before evaluating crossings. A delayed signal is not a current IEX trade.

**Screening.** Compute configurable features locally, initially price change from prior close and volume relative to comparable prior sessions at the same time of day. Use consistent split adjustments. Keep thresholds, weights and lookback configurable. Store the input cutoff, rule version, feature values, rank and selection reason. Show a sortable results table with separate daily, delayed and live timestamps. Distinguish new shortlist entries from live price alerts.

**Coverage checks.** Track eligible, evaluated and skipped counts with reasons such as no trades, insufficient history or missing data. Never substitute zero for missing prices. On failed pages or incomplete batches, mark the scan partial and retain the previous complete ranking. Test a full trading session for coverage, API usage, elapsed scan time and data age before claiming market-wide intraday performance.

## 008 · Strategy selection · Accepted capability, proposed defaults

Let the user choose a predefined rule set or a compatible registered model, edit parameters and set a shortlist size from 10 to 30. Start with price change and relative volume rules. Run selection after each successful scan or on demand against the latest complete snapshot. Rank deterministically, breaking ties by symbol. For each result show the rule or model version, relevant inputs, score, timestamp and reason for inclusion.

Keep user pins within the configured capacity. If fewer stocks qualify, show the shortfall and leave slots empty. If inputs are missing or a model is incompatible, explain the failure and preserve the previous shortlist with its timestamp. Never silently switch strategies. Save each selection for replay and comparison.

## 009 · Automatic user alerts · Accepted capability, proposed delivery

Deliver alerts through the dashboard and native OS notifications from the local backend. Request notification permission during setup, offer a test alert and show when delivery is unavailable. With the browser closed, the running backend continues monitoring and sending permitted OS notifications. Persist alerts and delivery status for later review. Remote delivery is undecided.

Let users enable event types and set thresholds per symbol or shortlist. Initial candidates include price crossings, percentage moves over a chosen window and unusual volume. Specify the price source, window, rearm condition and cooldown for each rule. Include symbol, trigger, observed value, threshold, source and event time in each alert. Do not evaluate windowed rules until enough comparable data is available. Keep feed outages distinct from stock events.

Verify that a crossing between UI refreshes sends one alert, reconnects do not duplicate it, and denied notification permission leaves a visible history entry. Test with the tab closed on macOS and Windows.

## 010 · Local model trainer, tester and registry · Accepted capability, proposed workflow

1. **Configure.** In the browser select a universe or symbol list, date range, bar interval, features, target variable, prediction horizon, model settings and chronological split dates. Example target: whether the split-adjusted close five trading sessions ahead exceeds today's close. Validate the requested history against provider limits before starting.
2. **Collect.** Automatically fetch missing market data, cache it and refresh on subsequent runs. Share request limits with the scanner and prioritize live monitoring. Record membership, timestamps, adjustments, missing rows and source versions in a reproducible dataset snapshot. Flag survivorship bias when historical membership is unavailable.
3. **Train.** Run a separate local worker so training cannot block incoming alerts. Show progress, cancellation and errors. Split by trading date across all symbols. Exclude labels whose horizon crosses a split boundary, fit preprocessing on training rows only and use only features available at prediction time.
4. **Test.** Tune on validation data and evaluate on a later held-out period against a simple baseline. Show dates, sample counts and target-appropriate metrics, such as precision among the top K picks for classification or mean absolute error for regression. These measure prediction quality. Trading simulation is outside this workflow.
5. **Register.** Automatically save each successfully tested model as an immutable local version with its preprocessing, feature schema, target, dataset reference, parameters, code version and evaluation report. Keep failed runs in the job history. Require explicit user selection to activate a version and allow reverting to an earlier one.

Acceptance test: run from an empty cache, repeat with cached data, reload the saved model after restart and reproduce its scores on a frozen snapshot. Verify live alerts continue during training and incompatible features prevent activation.

## 011 · Proprietary distribution · Accepted

Vibe Trader is closed source. The repository [notice](LICENSE) grants no public license. Keep source access restricted to authorized users. Before distribution, review dependency licenses and data-provider terms for the intended use, retain required third-party notices and document any separate end-user terms.

## 012 · Workspace isolation · Accepted

Keep Vibe Trader independent of Roblox. Do not access or use Roblox workspaces or materials from them for any project work. Do not store or share project materials in those workspaces. See [project instructions](AGENTS.md).

## 013 · Daily market dashboard · Implemented

FastAPI serves a local React/TypeScript build and read-only market and history endpoints. The All symbols tab starts in descending order of close times volume. Starred tickers are saved in browser local storage for the Selected tab until shared watchlist storage is introduced. Both tabs read the same split-adjusted close and compare with the exact previous NYSE session. Never substitute an older observation when a session is missing.

The UI rereads SQLite every minute. With a configured key, the backend checks for missing summaries for the two most recent completed trading sessions on startup and every 30 minutes, using 21:00 New York time as the daily cutoff. Longer backfills use the CLI. The displayed session date identifies the data vintage. Selected symbols will need a separate cadence when streaming is connected. Chart windows count available daily observations. Volume color follows close versus open.

## Open questions

- Which screening rules, security types and maximum data age should qualify for selection? Which economic series matter first?
- Should alerts include extended hours? Which rules and price inputs come first?
- Which alert triggers and delivery channels should be enabled by default?
- Which targets and model families should the first training workflow support?
- Which OS versions, CPU architectures and browsers should release testing cover?

## Decision history

- Initial draft proposed Python, local execution and a future trading workflow.
- Accepted Python with uv and local execution. Selected a browser dashboard for shared macOS and Windows UI, replacing the terminal-first proposal. Scoped the first release to live US stock alerts. Deferred execution and proposed frontend tools and measurable latency targets.
- Made free feed availability the constraint on monitoring frequency. Separated stock streams, economic releases and UI refresh rates.
- Expanded watchlist monitoring to automatic US market screening. The live subscription cap applies only to the shortlist.
- Confirmed four MVP functions including model training, testing and registration. Set the live shortlist to 10–30 stocks and reserved automated trading for the next phase.
- Adopted proprietary terms for project-owned material going forward. Earlier grants remain unaffected.

## 014 · Daily strategy plugins · Implemented

The backend runs explicitly registered, versioned Python strategies on demand. Strict Pydantic models validate inputs. A plugin requests daily fields and a session count, receives independent pandas matrices for the requested universe, and returns one explained evaluation per symbol. Whole missing sessions abort the run. Plugins handle missing individual observations. Pinned symbols consume capacity first. Eligible scores rank descending with alphabetical ties. Never fill shortfalls with rejected candidates.

SQLite stores successful requests with resolved defaults, input fingerprints, ordered selections and all evaluations. The fingerprint detects changed inputs but does not archive historical data vintages. This implementation uses the current Massive adjusted cache, including non-common securities. Model loading, shared feature computation, automated dispatch and updates to live subscriptions remain future work.

## 015 · Auto Selector · Implemented

Place Auto Selector beside Market monitor. List registered strategies with descriptions on the left and show ranked results for the dashboard session on the right. Stack the panels on narrow screens. Strategy metadata supplies the score label and format. Day % is the prior-session change, separate from the strategy score.

The UI previews default parameters without writing selection history. Show the top 10, 20 or 30 eligible results. Opening a symbol shows its chart. Only an explicit star action changes the user's watchlist.
