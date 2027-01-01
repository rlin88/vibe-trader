---
name: vibe-python
description: Use when writing, reviewing, testing or committing Python code in Vibe Trader.
---

Use Python 3.13 and uv at the project root. Run `uv sync --locked` and `uv run pre-commit install` once per checkout.

Type every function parameter including receivers with Self, and every return including None. Explicitly annotate constants, fields and locals on first assignment. Declare types before unpacking. Ensure loops, comprehensions, context managers and exceptions bind precise types through the iterable, context manager or exception class. Prefer TypedDict for provider payloads. Avoid Any and blanket ignores. Apply these rules to tests too.

Run `uv run pre-commit run --all-files` before committing. Review isort and Black changes, stage only intended edits and rerun until Flake8, type checks and tests pass. Never bypass hooks. Keep tests offline using mock transports and temporary databases. Exclude credentials and downloaded data from Git.
