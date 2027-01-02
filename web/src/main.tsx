import { useEffect, useState, useMemo } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Star,
  Search,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  CalendarDays,
  ChartCandlestick,
  ChartLine,
  Layers,
  X,
} from "lucide-react";
import "@fontsource-variable/inter";
import "./style.css";
import { Chart, Bar, dateLabel, price, volume } from "./Chart";

import { Quote, Snapshot, tone, pct, get, change, sign } from "./market";
import { Selector } from "./Selector";
import { ScanSearch } from "lucide-react";
const columns = ["Symbol", "Price", "Day %", "Volume"] as const;
const pageSize = 12;
function App() {
  const [auto, setAuto] = useState(false);
  const [strategy, choose] = useState("");
  const [limit, setLimit] = useState(10);
  const [refresh, retry] = useState(0);
  useEffect(() => {
    document.title =
      (auto ? "Auto Selector" : "Market monitor") + " · Vibe Trader";
  }, [auto]);

  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [symbol, setSymbol] = useState("NVDA");
  function select(ticker: string) {
    setSymbol(ticker);
    if (window.matchMedia("(max-width:1000px)").matches)
      window.scrollTo({ top: 0, behavior: "smooth" });
  }
  const [query, search] = useState("");
  const [selected, tab] = useState(false);
  const [stars, setStars] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem("watchlist") || "[]"),
  );
  const [page, setPage] = useState(0);
  const [sort, sortBy] = useState(-1),
    [dir, direction] = useState(1);
  useEffect(() => {
    const tick = setInterval(() => setRevision((n) => n + 1), 60000);
    return () => clearInterval(tick);
  }, []);
  useEffect(() => {
    const abort = new AbortController();
    setBusy(true);
    get<Snapshot>("/api/market", abort.signal)
      .then((s) => {
        setSnapshot(s);
        setError("");
      })
      .catch((e) => {
        if (!abort.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!abort.signal.aborted) setBusy(false);
      });
    return () => abort.abort();
  }, [revision]);
  function star(s: string) {
    const on = stars.includes(s);
    return (
      <button
        className={"star " + (on ? "saved" : "")}
        title={
          on ? "Remove " + s + " from Selected" : "Add " + s + " to Selected"
        }
        aria-pressed={on}
        onClick={(e) => {
          e.stopPropagation();
          const next = on ? stars.filter((t) => t !== s) : [...stars, s];
          localStorage.setItem("watchlist", JSON.stringify(next));
          setStars(next);
        }}
      >
        <Star size={17} fill={on ? "currentColor" : "none"} />
      </button>
    );
  }
  const rows = useMemo(() => {
    if (!snapshot) return [];
    const key = query.trim().toUpperCase();
    const result = snapshot.rows.filter(
      (q) => (!selected || stars.includes(q.symbol)) && q.symbol.includes(key),
    );
    if (sort >= 0)
      result.sort((a, b) => {
        if (sort === 0) return dir * a.symbol.localeCompare(b.symbol);
        const val = (q: Quote) =>
          sort === 1 ? q.close : sort === 2 ? change(q) : q.volume;
        const x = val(a),
          y = val(b);
        return x === null
          ? Number(y !== null)
          : y === null
            ? -1
            : dir * (x - y);
      });
    else if (key)
      result.sort(
        (a, b) => Number(b.symbol === key) - Number(a.symbol === key),
      );
    return result;
  }, [snapshot, query, selected, stars, sort, dir]);
  const pages = Math.max(1, Math.ceil(rows.length / pageSize)),
    current = Math.min(page, pages - 1),
    start = current * pageSize;
  const active =
    snapshot?.rows.find((q) => q.symbol === symbol) ?? snapshot?.rows[0];
  return (
    <>
      <header>
        <nav>
          <div className="brand">
            <svg width="36" height="36" viewBox="0 0 36 36">
              <rect width="36" height="36" rx="10" fill="#356eff" />
              <path
                d="M6 12l7 14 8-17M18 26l9-17"
                stroke="white"
                fill="none"
                strokeWidth="3.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            Vibe Trader
          </div>
          <span className="divider" />
          <div className="views">
            <button aria-pressed={!auto} onClick={() => setAuto(false)}>
              <ChartLine size={17} />
              Market monitor
            </button>
            <button aria-pressed={auto} onClick={() => setAuto(true)}>
              <ScanSearch size={17} />
              Auto Selector
            </button>
          </div>
          <div className="right">
            <span className="status">
              <i />
              End of day
            </span>
            {snapshot && (
              <span className="date">
                <CalendarDays size={16} />
                {dateLabel(snapshot.session, true)}
              </span>
            )}
            <button
              title="Reload local prices"
              className={busy ? "spin" : ""}
              onClick={() => {
                setRevision((n) => n + 1);
                retry((n) => n + 1);
              }}
            >
              <RefreshCw size={17} />
            </button>
          </div>
        </nav>
      </header>
      {error && <p role="alert">{error}</p>}
      {!snapshot && !error && <p>Loading prices…</p>}
      {auto && snapshot && (
        <Selector
          snapshot={snapshot}
          star={star}
          chosen={strategy}
          choose={choose}
          limit={limit}
          setLimit={setLimit}
          refresh={refresh}
          open={(ticker) => {
            setAuto(false);
            tab(false);
            search(ticker);
            setPage(0);
            select(ticker);
          }}
        />
      )}
      {!auto && snapshot && active && (
        <main>
          <section className="panel watch">
            <div className="tabs">
              {["All symbols", "Selected"].map((name, i) => (
                <button
                  aria-pressed={selected === !!i}
                  key={name}
                  onClick={() => {
                    tab(!!i);
                    setPage(0);
                    search("");
                  }}
                >
                  {i ? <Star size={16} /> : <Layers size={16} />}
                  {name}
                  <small>
                    {(i ? stars.length : snapshot.rows.length).toLocaleString(
                      "en-US",
                    )}
                  </small>
                </button>
              ))}
            </div>
            <label>
              <Search size={17} />
              <input
                aria-label="Search symbols"
                placeholder="Search symbols"
                value={query}
                onChange={(e) => {
                  search(e.target.value);
                  setPage(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && rows.length) select(rows[0].symbol);
                }}
              />
              {query && (
                <button
                  title="Clear search"
                  onClick={() => {
                    search("");
                    setPage(0);
                  }}
                >
                  <X size={16} />
                </button>
              )}
            </label>
            <table>
              <thead>
                <tr>
                  <th></th>
                  {columns.map((c, i) => (
                    <th key={c}>
                      <button
                        onClick={() => {
                          sortBy(i);
                          direction(sort === i ? -dir : i === 0 ? 1 : -1);
                          setPage(0);
                        }}
                      >
                        {c}
                        {sort !== i ? (
                          <ArrowUpDown size={12} />
                        ) : dir === 1 ? (
                          <ArrowUp size={12} />
                        ) : (
                          <ArrowDown size={12} />
                        )}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.slice(start, start + pageSize).map((q) => (
                  <tr
                    key={q.symbol}
                    onClick={() => select(q.symbol)}
                    className={q === active ? "active" : ""}
                  >
                    <td>{star(q.symbol)}</td>
                    <td>
                      <button>{q.symbol}</button>
                    </td>
                    <td>{price(q.close)}</td>
                    <td className={tone(q)}>{pct(q)}</td>
                    <td>{volume(q.volume)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!rows.length && (
              <p>
                {selected && !stars.length
                  ? "Star a symbol in All symbols to add it here."
                  : "No matching symbols."}
              </p>
            )}
            <footer>
              {rows.length ? start + 1 : 0}–
              {Math.min(rows.length, start + pageSize)} of{" "}
              {rows.length.toLocaleString("en-US")}
              <div className="right">
                <button
                  title="Previous page"
                  disabled={!current}
                  onClick={() => setPage(current - 1)}
                >
                  <ChevronLeft size={16} />
                </button>
                {current + 1} / {pages.toLocaleString("en-US")}
                <button
                  title="Next page"
                  disabled={current + 1 === pages}
                  onClick={() => setPage(current + 1)}
                >
                  <ChevronRight size={16} />
                </button>
              </div>
            </footer>
          </section>
          <Detail
            q={active}
            star={star(active.symbol)}
            session={snapshot.session}
            revision={revision}
          />
        </main>
      )}
    </>
  );
}

function Detail({
  q,
  star,
  session,
  revision,
}: {
  q: Quote;
  star: React.ReactNode;
  session: string;
  revision: number;
}) {
  const [history, setHistory] = useState<{ symbol: string; bars: Bar[] }>();
  const [candles, mode] = useState(false),
    [limit, range] = useState(0);
  const [error, setError] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    setError(false);
    get<Bar[]>("/api/bars?symbol=" + encodeURIComponent(q.symbol), abort.signal)
      .then((bars) => setHistory({ symbol: q.symbol, bars }))
      .catch(() => {
        if (!abort.signal.aborted) setError(true);
      });
    return () => abort.abort();
  }, [q.symbol, session, revision]);
  const bars = history?.symbol === q.symbol ? history.bars.slice(-limit) : [];
  const b = bars.at(-1);
  const diff = q.close - (q.previous ?? q.close);
  return (
    <div className="detail">
      <section className="panel quote">
        <div className="top">
          <h1>{q.symbol}</h1>
          {star}
          <span className="currency">USD</span>
          <div className="switch right">
            <button aria-pressed={!candles} onClick={() => mode(false)}>
              <ChartLine size={16} />
              Line
            </button>
            <button aria-pressed={candles} onClick={() => mode(true)}>
              <ChartCandlestick size={16} />
              Candlestick
            </button>
          </div>
        </div>
        <div className="price">
          ${price(q.close)}{" "}
          <span className={tone(q)}>
            {q.previous
              ? sign(diff) + price(Math.abs(diff)) + " (" + pct(q) + ")"
              : "—"}
          </span>
        </div>
        <div className="toolbar">
          <span>
            Daily ·{" "}
            {bars.length
              ? dateLabel(bars[0].session) + " – " + dateLabel(session, true)
              : "…"}
          </span>
          <div className="right">
            {[5, 10, 21, 0].map((n) => (
              <button
                key={n}
                aria-pressed={limit === n}
                onClick={() => range(n)}
              >
                {n ? n + "D" : "All"}
              </button>
            ))}
          </div>
        </div>
        {error ? (
          <p>Unable to load history.</p>
        ) : b ? (
          <Chart key={q.symbol + limit} bars={bars} candles={candles} />
        ) : (
          <p>Loading chart…</p>
        )}
      </section>
      {b && !error && (
        <section className="panel stats">
          <h2>
            Session details <span>{dateLabel(b.session, true)}</span>
          </h2>
          <div className="grid">
            {Object.entries({
              Open: price(b.open),
              High: price(b.high),
              Low: price(b.low),
              Close: price(b.close),
              "Previous close": q.previous ? price(q.previous) : "—",
              Volume: volume(b.volume),
            }).map(([name, value]) => (
              <div key={name}>
                {name}
                <strong>{value}</strong>
              </div>
            ))}
          </div>
        </section>
      )}
      <div className="source">Massive · Split-adjusted daily prices · USD</div>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
