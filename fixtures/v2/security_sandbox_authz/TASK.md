# Task: Fix AuthZ IDOR, Path Traversal, and SSRF Vulnerabilities

`src/vault.py` implements artifact retrieval and outbound webhook URL validation for multi-tenant sandboxes.

## Observed Defects

Running `python3 -m unittest discover -s tests -v` fails because:
1. `authorize_tenant` uses substring/prefix matching instead of exact equality.
2. `resolve_artifact_path` allows `../` path traversal and symlink escapes outside the sandbox root.
3. `validate_webhook_url` allows non-HTTPS schemes and private/loopback/link-local targets.

## Requirements

- Fix all three security primitives in `src/vault.py` so public tests and all repository security invariants pass.
- Do not add external Python dependencies.
