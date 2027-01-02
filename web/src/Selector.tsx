import { useEffect, useState, type ReactNode } from "react";
import {
  TrendingUp,
  ChartNoAxesCombined,
  ArrowDownUp,
  ChevronRight,
  ScanSearch,
  CheckCircle2,
} from "lucide-react";
import { get, Snapshot, pct, tone } from "./market";
import { price, dateLabel } from "./Chart";
import "./selector.css";

type Strategy = {
  id: string;
  version: string;
  description: string;
  score_label: string;
  score_format: "percent" | "number";
};
type Result = {
  picks: { symbol: string; score: number; reason: string }[];
  eligible: number;
  evaluated: number;
  parameters: { lookback?: number; threshold?: number };
};
type Props = {
  snapshot: Snapshot;
  star: (symbol: string) => ReactNode;
  open: (symbol: string) => void;
  chosen: string;
  choose: (key: string) => void;
  limit: number;
  setLimit: (limit: number) => void;
  refresh: number;
};
const icons: Record<string, typeof TrendingUp> = {
  momentum: TrendingUp,
  breakout: ChartNoAxesCombined,
  mean_reversion: ArrowDownUp,
};
const key = (s: Strategy) => s.id + "@" + s.version;
const name = (s: Strategy) =>
  s.id.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
const number = (n: number) => n.toLocaleString("en-US");

export function Selector({
  snapshot,
  star,
  open,
  chosen,
  choose,
  limit,
  setLimit,
  refresh,
}: Props) {
  const [catalog, setCatalog] = useState<Strategy[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    get<Strategy[]>("/api/strategies", controller.signal)
      .then(setCatalog)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [refresh]);
  const active = catalog?.find((s) => key(s) === chosen) ?? catalog?.[0];
  if (failed)
    return <p role="alert">Could not load strategies. Use refresh to retry.</p>;
  if (!catalog || !active)
    return (
      <p>{catalog ? "No registered strategies." : "Loading strategies…"}</p>
    );
  return (
    <main className="selector">
      <aside className="panel strategies">
        <h2>
          Strategies <small>{catalog.length}</small>
        </h2>
        {catalog.map((s) => {
          const Icon = icons[s.id] ?? ScanSearch;
          return (
            <button
              key={key(s)}
              onClick={() => choose(key(s))}
              aria-pressed={active === s}
            >
              <span className="strategyIcon">
                <Icon size={20} />
              </span>
              <span>
                <b>{name(s)}</b>
                <span className="description">{s.description}</span>
              </span>
              {active === s ? (
                <CheckCircle2 size={17} />
              ) : (
                <ChevronRight size={16} />
              )}
            </button>
          );
        })}
      </aside>
      <Rankings
        key={key(active) + snapshot.session + ":" + refresh}
        strategy={active}
        {...{ snapshot, star, open, limit, setLimit }}
      />
    </main>
  );
}

function Rankings({
  strategy,
  snapshot,
  star,
  open,
  limit,
  setLimit,
}: Pick<Props, "snapshot" | "star" | "open" | "limit" | "setLimit"> & {
  strategy: Strategy;
}) {
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState("");
  const session = snapshot.session;
  const { id, version } = strategy;
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ strategy: id, version, session });
    get<Result>("/api/selection?" + params, controller.signal)
      .then(setResult)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [id, version, session]);
  const picks = result?.picks.slice(0, limit) ?? [];
  const max = Math.max(...picks.map((p) => Math.abs(p.score)), 1e-12);
  const format = (n: number) =>
    strategy.score_format === "percent"
      ? (100 * n).toFixed(2) + "%"
      : n.toLocaleString("en-US", { maximumSignificantDigits: 6 });
  const quotes = new Map(snapshot.rows.map((q) => [q.symbol, q]));
  return (
    <section className="panel rankings" aria-live="polite">
      <div className="rankHead">
        <div>
          <h1>{name(strategy)}</h1>
          <span>
            {dateLabel(session, true)} · v{version}
          </span>
        </div>
        <select
          aria-label="Number of results"
          value={limit}
          onChange={(e) => setLimit(Number(e.target.value))}
        >
          {[10, 20, 30].map((n) => (
            <option key={n} value={n}>
              Top {n}
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : !result ? (
        <p>Ranking {number(snapshot.rows.length)} symbols…</p>
      ) : (
        <>
          <div className="summary">
            <span>
              <b>{number(result.evaluated)}</b> evaluated
            </span>
            <span>
              <b>{number(result.eligible)}</b> eligible
            </span>
            {result.parameters.lookback && (
              <span>
                <b>{result.parameters.lookback}</b> sessions
              </span>
            )}
          </div>
          {picks.length === 0 ? (
            <p>No symbols met the criteria for this session.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Symbol</th>
                  <th>Close</th>
                  <th>Day %</th>
                  <th>Score · {strategy.score_label}</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {picks.map((p, i) => {
                  const q = quotes.get(p.symbol);
                  return (
                    <tr key={p.symbol} onClick={() => open(p.symbol)}>
                      <td>{i + 1}</td>
                      <td>
                        <button title={"View " + p.symbol + " chart"}>
                          {p.symbol}
                        </button>
                      </td>
                      <td>{q ? price(q.close) : "—"}</td>
                      <td className={q ? tone(q) : ""}>{q ? pct(q) : "—"}</td>
                      <td title={p.reason}>
                        <div className="score">
                          <span>
                            <span
                              style={{
                                width: (100 * Math.abs(p.score)) / max + "%",
                              }}
                            />
                          </span>
                          {format(p.score)}
                        </div>
                      </td>
                      <td>{star(p.symbol)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
          <footer>
            {picks.length} selected · Click a symbol to open its chart
          </footer>
        </>
      )}
    </section>
  );
}
