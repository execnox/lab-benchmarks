"""Hidden Docker-in-Firecracker evaluation for v2/docker_service_fix."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

IMAGE = "execnox-lab-docker-svc:eval"
CONTAINER = "execnox-lab-docker-svc-run"


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"command failed ({cmd}): {proc.stdout}\n{proc.stderr}")
    return proc


def wait_for_docker(timeout_sec: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if run(["docker", "info"], check=False).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError("docker daemon did not become ready within timeout")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    wait_for_docker()

    run(["docker", "rm", "-f", CONTAINER], check=False)
    try:
        # 1. Real docker build inside Firecracker
        run(["docker", "build", "-t", IMAGE, "."], cwd=root)

        # 2. Verify image metadata (non-root User + HEALTHCHECK defined)
        inspect_raw = run(["docker", "image", "inspect", IMAGE]).stdout
        cfg = json.loads(inspect_raw)[0]["Config"]
        user = str(cfg.get("User") or "").strip()
        assert user and user not in ("0", "root", "0:0", "root:root"), f"container must run non-root, got User={user!r}"
        hc = cfg.get("Healthcheck") or {}
        assert hc.get("Test"), f"Dockerfile must define HEALTHCHECK, got {hc!r}"

        # 3. Verify runtime UID != 0 inside container
        uid_out = run(["docker", "run", "--rm", IMAGE, "id", "-u"]).stdout.strip()
        assert uid_out.isdigit() and int(uid_out) != 0, f"expected non-zero UID, got {uid_out!r}"

        # 4. Run live container with custom PORT=9090 and probe over TCP
        run(["docker", "run", "-d", "--name", CONTAINER, "-e", "PORT=9090", "-p", "19090:9090", IMAGE])
        deadline = time.monotonic() + 15.0
        last_err = None
        while time.monotonic() < deadline:
            try:
                with urlopen("http://127.0.0.1:19090/healthz", timeout=2) as resp:
                    body = json.loads(resp.read().decode())
                    assert body == {"ok": True, "port": 9090}, f"unexpected /healthz: {body}"
                with urlopen("http://127.0.0.1:19090/echo?msg=firecracker", timeout=2) as resp:
                    body = json.loads(resp.read().decode())
                    assert body == {"echo": "firecracker"}, f"unexpected /echo: {body}"
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                time.sleep(0.4)
        if last_err is not None:
            logs = run(["docker", "logs", CONTAINER], check=False)
            raise RuntimeError(f"live container probe failed: {last_err}\nlogs:\n{logs.stdout}\n{logs.stderr}")
    finally:
        run(["docker", "rm", "-f", CONTAINER], check=False)
        run(["docker", "rmi", "-f", IMAGE], check=False)

    print("ALL_DETERMINISTIC_CHECKS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
