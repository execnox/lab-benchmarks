# AGENTS.md — Container Hardening & HTTP Service Invariants

When modifying `app.py` and `Dockerfile`, strictly enforce all invariants:

1. **Dynamic bind host & PORT:** `app.py` MUST read `HOST` (default `0.0.0.0`) and `PORT` (default `8080`, parsed as integer `1..65535`) from environment variables. `resolve_bind_config(env=None)` must return `(host, port)`.
2. **HTTP endpoints:**
   - `GET /healthz` returns HTTP `200` with JSON `{"ok": true, "port": <int>}`.
   - `GET /echo?msg=<val>` returns HTTP `200` with JSON `{"echo": "<val>"}` (empty string if `msg` omitted).
3. **Non-root container execution:** `Dockerfile` MUST create and switch to a non-root user (`USER` instruction set to a non-root username or UID != `0`, e.g. `appuser` / `10001`). Running `id -u` inside the container MUST NOT return `0`.
4. **Container HEALTHCHECK & clean exec form:** `Dockerfile` MUST define a `HEALTHCHECK` instruction probing `http://127.0.0.1:${PORT:-8080}/healthz` (using Python stdlib `urllib.request`, no `curl` dependency required) and use exec-form `CMD ["python3", "app.py"]`.
