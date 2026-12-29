# Task: Refactor Route Config Schema Across 4 Modules

The `src/` package (`models.py`, `parser.py`, `router.py`, `cli.py`) loads and resolves HTTP gateway route policies.

## Observed Defect

We are migrating route definitions from flat `timeout_sec` to a structured `policy` object (`timeout_ms`, `retries`, `fallback_target`), while keeping backward compatibility with legacy v1 configs. Currently `python3 -m unittest discover -s tests -v` fails because `models.py`, `parser.py`, `router.py`, and `cli.py` do not support the new `RoutePolicy` schema consistently.

## Requirements

- Refactor `src/models.py`, `src/parser.py`, `src/router.py`, and `src/cli.py` so all public tests and schema migration invariants pass.
- Do not add external dependencies.
