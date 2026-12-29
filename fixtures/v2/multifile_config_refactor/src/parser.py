"""Config parser for gateway routes."""

from __future__ import annotations

from typing import Any

from src.models import RouteRule


def parse_routes(config: dict[str, Any]) -> list[RouteRule]:
    out: list[RouteRule] = []
    for raw in config.get("routes", []):
        out.append(
            RouteRule(
                prefix=str(raw["prefix"]),
                target=str(raw["target"]),
                timeout_sec=int(raw.get("timeout_sec", 5)),
            )
        )
    return out
