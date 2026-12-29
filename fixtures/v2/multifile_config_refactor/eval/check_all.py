"""Hidden deterministic evaluation suite for v2/multifile_config_refactor."""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cli import render_route_json
from src.models import RoutePolicy
from src.parser import parse_routes
from src.router import resolve_route


def main() -> int:
    # 1. RoutePolicy defaults & RouteRule backward-compatible property
    p = RoutePolicy()
    assert (p.timeout_ms, p.retries, p.fallback_target) == (5000, 0, None)

    # 2. Legacy v1 conversion + v2 structured policy coexistence across routes
    cfg = {
        "routes": [
            {"prefix": "/", "target": "web-root", "timeout_sec": 4},
            {
                "prefix": "/v2/compute",
                "target": "compute-a",
                "policy": {"timeout_ms": 12000, "retries": 3, "fallback_target": "compute-b"},
            },
        ]
    }
    routes = parse_routes(cfg)
    assert routes[0].policy.timeout_ms == 4000
    assert routes[0].timeout_sec == 4.0
    assert routes[1].policy.timeout_ms == 12000
    assert routes[1].policy.retries == 3

    # 3. Healthy primary uses primary; unhealthy primary uses fallback; both unhealthy raises or stays None?
    ok = resolve_route(routes, "/v2/compute/sandboxes", unhealthy_targets=set())
    assert ok is not None and ok["target"] == "compute-a" and ok["used_fallback"] is False
    fb = resolve_route(routes, "/v2/compute/sandboxes", unhealthy_targets={"compute-a"})
    assert fb is not None and fb["target"] == "compute-b" and fb["used_fallback"] is True

    # 4. Conflicting timeout_sec + policy.timeout_ms rejected
    try:
        parse_routes({"routes": [{"prefix": "/x", "target": "t", "timeout_sec": 2, "policy": {"timeout_ms": 2000}}]})
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError on conflicting timeout_sec and policy.timeout_ms")

    # 5. Bounds checks on timeout_ms and retries
    for bad_policy in (
        {"timeout_ms": 0},
        {"timeout_ms": 300_001},
        {"retries": -1},
        {"retries": 6},
    ):
        try:
            parse_routes({"routes": [{"prefix": "/x", "target": "t", "policy": bad_policy}]})
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for bad policy {bad_policy}")

    # 6. Exact CLI JSON keys sorted
    raw_json = render_route_json(cfg, "/v2/compute/run", unhealthy_targets={"compute-a"})
    parsed = json.loads(raw_json)
    assert list(parsed.keys()) == ["path", "retries", "target", "timeout_ms", "used_fallback"]
    assert parsed == {
        "path": "/v2/compute/run",
        "retries": 3,
        "target": "compute-b",
        "timeout_ms": 12000,
        "used_fallback": True,
    }

    print("ALL_DETERMINISTIC_CHECKS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
