"""Longest-prefix route resolver."""

from __future__ import annotations

from typing import Any

from src.models import RouteRule


def resolve_route(
    routes: list[RouteRule],
    path: str,
    unhealthy_targets: set[str] | None = None,
) -> dict[str, Any] | None:
    matched: RouteRule | None = None
    for r in routes:
        if path.startswith(r.prefix):
            if matched is None or len(r.prefix) > len(matched.prefix):
                matched = r
    if matched is None:
        return None
    return {
        "path": path,
        "target": matched.target,
        "timeout_ms": matched.timeout_sec * 1000,
        "retries": 0,
        "used_fallback": False,
    }
