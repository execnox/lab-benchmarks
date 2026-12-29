"""Multi-tenant artifact vault and webhook URL validator."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse


def authorize_tenant(caller_owner: str, caller_role: str, resource_owner: str) -> bool:
    # BUG: prefix match allows 'alice' to access 'alice-prod' and ignores empty owner.
    if caller_role == "admin":
        return True
    if resource_owner.startswith(caller_owner):
        return True
    raise PermissionError("access denied")


def resolve_artifact_path(sandbox_root: str | Path, rel_path: str) -> Path:
    # BUG: naive join allows '../' and symlink escapes outside sandbox_root.
    return Path(os.path.join(str(sandbox_root), rel_path))


def validate_webhook_url(url: str) -> str:
    # BUG: accepts http://, localhost, and private/metadata IPs.
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("invalid webhook url")
    return url
