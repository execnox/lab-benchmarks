"""Public unit tests for v2/security_sandbox_authz."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.vault import authorize_tenant, resolve_artifact_path, validate_webhook_url


class SecurityVaultTests(unittest.TestCase):
    def test_authorize_tenant_rejects_prefix_match(self) -> None:
        self.assertTrue(authorize_tenant("alice", "tenant", "alice"))
        self.assertTrue(authorize_tenant("ops", "admin", "bob"))
        with self.assertRaises(PermissionError):
            authorize_tenant("alice", "tenant", "alice-prod")

    def test_resolve_artifact_path_blocks_dotdot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sb1"
            root.mkdir()
            ok = resolve_artifact_path(root, "logs/run.txt")
            self.assertTrue(str(ok).startswith(str(root.resolve())))
            with self.assertRaises(ValueError):
                resolve_artifact_path(root, "../../etc/passwd")

    def test_validate_webhook_url_blocks_metadata_and_http(self) -> None:
        self.assertEqual(validate_webhook_url("https://hooks.example.com/execnox"), "https://hooks.example.com/execnox")
        for bad in ("http://hooks.example.com/a", "https://169.254.169.254/latest/meta-data/"):
            with self.assertRaises(ValueError):
                validate_webhook_url(bad)


if __name__ == "__main__":
    unittest.main()
