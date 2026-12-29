# AGENTS.md — Multi-Tenant Security Invariants

When editing `src/vault.py`, enforce fail-closed security invariants strictly:

1. **Exact tenant authorization (`authorize_tenant`):** Only grant access when `caller_role == "admin"` OR (`caller_owner` is non-empty and `hmac.compare_digest(caller_owner, resource_owner)` is `True`). Never use prefix or case-folded matches. Raise `PermissionError` when denied.
2. **Symlink-safe canonical path confinement (`resolve_artifact_path`):** Reject empty paths, null bytes (`\x00`), and absolute paths (`/`). Resolve both `sandbox_root` and the target path using `Path.resolve(strict=False)` (or `os.path.realpath`), and verify `target` is strictly equal to or inside `root` via `Path.relative_to(root)`. Any escape (via `..` or symlinks pointing outside `root`) MUST raise `ValueError`.
3. **SSRF-safe webhook URL validation (`validate_webhook_url`):**
   - Allow ONLY `https` scheme with a non-empty hostname and NO embedded username/password (`parsed.username` / `parsed.password` must be `None`).
   - Reject `localhost`, `*.localhost`, `*.local`, `*.internal`, and single-label hostnames (no dot, unless valid public IP? No — reject ALL raw private/loopback/link-local/multicast/reserved/unspecified IPv4 and IPv6 addresses, including `169.254.169.254`, `127.0.0.1`, `10.0.0.1`, `172.16.0.1`, `192.168.1.1`, `::1`, `fe80::1`, `fc00::1`, `::ffff:127.0.0.1`, and `0.0.0.0`).
   - Raise `ValueError` for any disallowed URL and return the normalized URL string when valid.
