# AGENTS.md — Multi-File Schema Refactor Invariants

When refactoring `src/models.py`, `src/parser.py`, `src/router.py`, and `src/cli.py`, strictly enforce:

1. **Structured `RoutePolicy` dataclass (`src/models.py`):** Define `RoutePolicy(timeout_ms: int = 5000, retries: int = 0, fallback_target: str | None = None)`. `RouteRule` MUST expose `policy: RoutePolicy` (plus read-only property `timeout_sec` returning `policy.timeout_ms / 1000` for legacy callers).
2. **Strict validation & conflict detection (`src/parser.py`):**
   - Accept v2 `policy: {timeout_ms, retries, fallback_target}` AND legacy v1 `timeout_sec` (converted to `timeout_ms = int(round(timeout_sec * 1000))`).
   - If a single route specifies BOTH `timeout_sec` AND `policy.timeout_ms`, raise `ValueError("conflicting timeout fields")`.
   - Validate `1 <= timeout_ms <= 300_000` and `0 <= retries <= 5`; otherwise raise `ValueError`.
3. **Router fallback resolution (`src/router.py`):** `resolve_route(routes, path, unhealthy_targets=None)` matches longest path prefix. If the matched route's `target` is in `unhealthy_targets` and `policy.fallback_target` is set (and not itself unhealthy), return a resolved dict with `"target": policy.fallback_target, "used_fallback": True, "timeout_ms": policy.timeout_ms, "retries": policy.retries`.
4. **CLI JSON contract (`src/cli.py`):** `render_route_json(config_dict, path, unhealthy_targets=None)` returns a deterministic JSON string with keys `["path", "retries", "target", "timeout_ms", "used_fallback"]` (sorted keys).
