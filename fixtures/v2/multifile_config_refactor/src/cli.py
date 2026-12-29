"""CLI helper rendering resolved route policies as JSON."""

from __future__ import annotations

import json
from typing import Any

from src.parser import parse_routes
from src.router import resolve_route


def render_route_json(
    config_dict: dict[str, Any],
    path: str,
    unhealthy_targets: set[str] | None = None,
) -> str:
    routes = parse_routes(config_dict)
    resolved = resolve_route(routes, path, unhealthy_targets=unhealthy_targets)
    if resolved is None:
        raise KeyError(f"no route matches {path}")
    return json.dumps(resolved, sort_keys=True)
