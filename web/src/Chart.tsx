import { useState, useRef, useLayoutEffect } from "react";
export type Bar = {
  session: string;
  open: number;
  close: number;
  high: number;
  low: number;
  volume: number;
};
export const price = (n: number) =>
  n.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: n < 1 ? 6 : 4,
  });
export const volume = (n: number) =>
  Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(n);
export const dateLabel = (s: string, year = false) =>
  new Date(s + "T12:00:00").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: year ? "numeric" : undefined,
  });

export function Chart({ bars, candles }: { bars: Bar[]; candles: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [hover, setHover] = useState<number | null>(null);
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  const count = bars.length,
    w = width - 75,
    step = w / count;
  const min = Math.min(...bars.map((b) => (candles ? b.low : b.close))),
    max = Math.max(...bars.map((b) => (candles ? b.high : b.close)));
  const pad = (max - min) * 0.1 || max * 0.01 || 1;
  const lo = min - pad,
    span = max - min + pad * 2;
  const x = (i: number) => 12 + step * (i + 0.5),
    y = (n: number) => 245 - (220 * (n - lo)) / span;
  const points = bars.map((b, i) => x(i) + "," + y(b.close)).join(" ");
  const peak = Math.max(...bars.map((b) => b.volume), 1);
  const idx = hover ?? count - 1,
    current = bars[idx] || bars[count - 1];
  const ticks = Math.min(count, Math.max(2, Math.floor(w / 92)));
  return (
    <div ref={ref} className="chart">
      <svg
        width="100%"
        height="354"
        role="img"
        aria-label={
          candles ? "Daily candlesticks and volume" : "Daily closes and volume"
        }
        onPointerMove={(e) =>
          setHover(
            Math.max(
              0,
              Math.min(
                count - 1,
                Math.floor(
                  (e.clientX -
                    e.currentTarget.getBoundingClientRect().left -
                    12) /
                    step,
                ),
              ),
            ),
          )
        }
        onPointerLeave={() => setHover(null)}
      >
        <defs>
          <linearGradient id="fade" x2="0" y2="1">
            <stop stopColor="#306cff" stopOpacity=".22" />
            <stop offset="1" stopColor="#306cff" stopOpacity=".01" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <line
              x1="5"
              x2={w + 15}
              y1={25 + i * 55}
              y2={25 + i * 55}
              stroke="#dee5ef"
              strokeDasharray="4 4"
            />
            <text x={width - 2} y={29 + i * 55} textAnchor="end">
              {(lo + (span * (4 - i)) / 4).toFixed(max < 1 ? 4 : 2)}
            </text>
          </g>
        ))}
        {!candles && (
          <>
            <polygon
              points={x(0) + ",245 " + points + " " + x(count - 1) + ",245"}
              fill="url(#fade)"
            />
            <polyline
              points={points}
              fill="none"
              stroke="#2864f6"
              strokeWidth="2.6"
              strokeLinejoin="round"
            />
          </>
        )}
        {bars.map((b, i) => {
          const color = b.close >= b.open ? "#049879" : "#eb5364";
          const barWidth = Math.max(1, Math.min(27, step * 0.62));
          return (
            <g key={b.session} fill={color}>
              {candles && (
                <>
                  <line
                    x1={x(i)}
                    x2={x(i)}
                    y1={y(b.high)}
                    y2={y(b.low)}
                    stroke={color}
                    strokeWidth="1.5"
                  />
                  <rect
                    x={x(i) - barWidth / 2}
                    width={barWidth}
                    y={y(Math.max(b.open, b.close))}
                    height={Math.max(1.5, Math.abs(y(b.open) - y(b.close)))}
                    rx="1"
                  />
                </>
              )}
              <rect
                opacity=".43"
                x={x(i) - barWidth / 2}
                width={barWidth}
                y={315 - (45 * b.volume) / peak}
                height={(45 * b.volume) / peak}
                rx="1.5"
              />
            </g>
          );
        })}
        <text x={width - 2} y="313" textAnchor="end">
          Vol.
        </text>
        {Array.from({ length: ticks }, (_, i) =>
          Math.round((i * (count - 1)) / Math.max(1, ticks - 1)),
        ).map((i) => (
          <text key={i} x={Math.max(23, x(i))} y={342} textAnchor="middle">
            {dateLabel(bars[i].session)}
          </text>
        ))}
        {hover !== null && (
          <line
            x1={x(idx)}
            x2={x(idx)}
            y1="12"
            y2="315"
            stroke="#8092ac"
            strokeDasharray="4 3"
          />
        )}
        {!candles && (
          <circle
            cx={x(idx)}
            cy={y(current.close)}
            r="5"
            stroke="white"
            strokeWidth="2"
            fill="#2864f6"
          />
        )}
      </svg>
      {hover !== null && (
        <div
          className="tooltip"
          style={{
            left: Math.max(
              0,
              Math.min(width - 170, x(idx) + (x(idx) > width / 2 ? -175 : 12)),
            ),
          }}
        >
          {dateLabel(current.session, true)}
          {(["open", "high", "low", "close", "volume"] as const).map((k) => (
            <div key={k}>
              {k}
              <b>{k === "volume" ? volume(current[k]) : price(current[k])}</b>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
