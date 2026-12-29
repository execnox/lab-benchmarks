"""Public unit tests for v2/multifile_config_refactor."""

from __future__ import annotations

import json
import unittest

from src.cli import render_route_json
from src.parser import parse_routes


class RouteRefactorTests(unittest.TestCase):
    def test_v2_policy_and_fallback(self) -> None:
        cfg = {
            "routes": [
                {
                    "prefix": "/api",
                    "target": "svc-primary",
                    "policy": {"timeout_ms": 2500, "retries": 2, "fallback_target": "svc-backup"},
                }
            ]
        }
        out = json.loads(render_route_json(cfg, "/api/v1/items", unhealthy_targets={"svc-primary"}))
        self.assertEqual(out["target"], "svc-backup")
        self.assertTrue(out["used_fallback"])
        self.assertEqual(out["timeout_ms"], 2500)
        self.assertEqual(out["retries"], 2)

    def test_legacy_v1_timeout_sec_still_works(self) -> None:
        cfg = {"routes": [{"prefix": "/legacy", "target": "svc-old", "timeout_sec": 3}]}
        routes = parse_routes(cfg)
        self.assertEqual(routes[0].policy.timeout_ms, 3000)
        self.assertEqual(routes[0].timeout_sec, 3.0)


if __name__ == "__main__":
    unittest.main()
