"""Route data models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RouteRule:
    prefix: str
    target: str
    timeout_sec: int = 5
