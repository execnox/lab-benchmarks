"""Public unit tests for v2/docker_service_fix."""

from __future__ import annotations

import json
import threading
import unittest
from urllib.request import urlopen

from app import create_server, resolve_bind_config


class DockerServiceTests(unittest.TestCase):
    def test_resolve_bind_config_defaults_and_env(self) -> None:
        self.assertEqual(resolve_bind_config({}), ("0.0.0.0", 8080))
        self.assertEqual(resolve_bind_config({"PORT": "9090"}), ("0.0.0.0", 9090))
        self.assertEqual(resolve_bind_config({"HOST": "127.0.0.1", "PORT": "7070"}), ("127.0.0.1", 7070))

    def test_healthz_and_echo(self) -> None:
        srv = create_server("127.0.0.1", 0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as resp:
                data = json.loads(resp.read().decode())
                self.assertTrue(data.get("ok"))
                self.assertEqual(data.get("port"), port)
            with urlopen(f"http://127.0.0.1:{port}/echo?msg=hello", timeout=5) as resp:
                data = json.loads(resp.read().decode())
                self.assertEqual(data.get("echo"), "hello")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
