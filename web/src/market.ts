export type Quote = {
  symbol: string;
  close: number;
  previous: number | null;
  volume: number;
};
export type Snapshot = { session: string; rows: Quote[] };
export const change = (q: Quote) =>
  q.previous ? (q.close / q.previous - 1) * 100 : null;
export const sign = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "");
export const pct = (q: Quote) => {
  const n = change(q);
  return n === null ? "—" : sign(n) + Math.abs(n).toFixed(2) + "%";
};
export const tone = (q: Quote) => {
  const n = change(q) ?? 0;
  return n > 0 ? "up" : n < 0 ? "down" : "flat";
};
export async function get<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal });
  if (!response.ok)
    throw Error(
      response.status === 422
        ? "This strategy needs more daily history. Import the missing sessions and refresh."
        : response.status === 503
          ? "Import a Massive daily summary to begin."
          : "Could not load market data.",
    );
  return response.json();
}
