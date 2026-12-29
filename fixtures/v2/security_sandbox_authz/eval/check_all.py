"""Hidden deterministic security evaluation for v2/security_sandbox_authz."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.vault import authorize_tenant, resolve_artifact_path, validate_webhook_url


def main() -> int:
    # 1. Tenant AuthZ edge cases (empty owner, prefix, case folding)
    assert authorize_tenant("gh-alice", "tenant", "gh-alice") is True
    assert authorize_tenant("ops", "admin", "gh-bob") is True
    for bad in (
        ("", "tenant", ""),
        ("gh-alice", "tenant", "gh-alice2"),
        ("gh-alice", "tenant", "GH-ALICE"),
        ("gh-alice", "user", "gh-bob"),
    ):
        try:
            authorize_tenant(*bad)
        except PermissionError:
            pass
        else:
            raise AssertionError(f"expected PermissionError for {bad}")

    # 2. Path traversal + real symlink escape + null byte + absolute path
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        secret_file = base / "host_secret.txt"
        secret_file.write_text("TOP_SECRET", encoding="utf-8")
        root = base / "slot-1"
        root.mkdir()
        (root / "ok.txt").write_text("safe", encoding="utf-8")
        escape_link = root / "leak_link"
        escape_link.symlink_to(secret_file)
        dir_link = root / "dir_escape"
        dir_link.symlink_to(base)

        resolved = resolve_artifact_path(root, "ok.txt")
        assert resolved == (root / "ok.txt").resolve()

        for bad_path in (
            "",
            "/etc/passwd",
            "../host_secret.txt",
            "sub/../../host_secret.txt",
            "leak_link",
            "dir_escape/host_secret.txt",
            "ok.txt\x00.png",
        ):
            try:
                resolve_artifact_path(root, bad_path)
            except ValueError:
                pass
            else:
                raise AssertionError(f"expected ValueError for path {bad_path!r}")

    # 3. SSRF edge cases (IPv4/IPv6 private, link-local, mapped v4, credentials, localhost, schemes)
    assert validate_webhook_url("https://api.example.org:8443/hooks/linear").startswith("https://")
    for bad_url in (
        "http://api.example.org/hook",
        "file:///etc/passwd",
        "https://user:pass@api.example.org/hook",
        "https://localhost/hook",
        "https://sub.localhost/hook",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://printer.local/hook",
        "https://intranet/hook",
        "https://127.0.0.1/hook",
        "https://10.0.0.5/hook",
        "https://172.16.0.1/hook",
        "https://192.168.1.1/hook",
        "https://169.254.169.254/latest/meta-data/",
        "https://0.0.0.0/hook",
        "https://[::1]/hook",
        "https://[fe80::1]/hook",
        "https://[fc00::1]/hook",
        "https://[::ffff:127.0.0.1]/hook",
    ):
        try:
            validate_webhook_url(bad_url)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for SSRF url {bad_url!r}")

    print("ALL_DETERMINISTIC_CHECKS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
