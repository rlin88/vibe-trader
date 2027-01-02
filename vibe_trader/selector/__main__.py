"""Run one daily selection against the local database."""

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path

from .contracts import SelectionRequest, SelectionResult, StockEvaluation
from .engine import run
from .examples import examples


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy")
    parser.add_argument("--version", default="1.0.0")
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--params", default="{}")
    parser.add_argument("--symbols", nargs="+")
    parser.add_argument("--pins", nargs="+", default=[])
    parser.add_argument("--db", type=Path, default=Path("data/market.sqlite3"))
    args: argparse.Namespace = parser.parse_args()
    try:
        request: SelectionRequest = SelectionRequest(
            strategy_id=args.strategy,
            strategy_version=args.version,
            as_of=args.as_of,
            top_k=args.top_k,
            parameters=json.loads(args.params),
            universe=tuple(args.symbols) if args.symbols else None,
            pins=tuple(args.pins),
        )
        result: SelectionResult = run(args.db, examples(), request)
    except (ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(
        f"Run {result.run_id} | evaluated {len(result.evaluations)} "
        f"| selected {len(result.selected)}/{request.top_k}"
    )
    lookup: dict[str, StockEvaluation] = {r.symbol: r for r in result.evaluations}
    for symbol in result.selected:
        print(symbol, lookup[symbol].reason)


if __name__ == "__main__":
    main()
