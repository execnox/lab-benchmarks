"""Parallel multi-task benchmark suite runner for testing user AGENTS.md, models, and coding agents."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import shlex
import time
from typing import Any

from .spec import BenchmarkFixture, load_fixture


@dataclass(frozen=True)
class SuiteDefinition:
    suite_id: str
    title: str
    description: str
    fixtures: list[BenchmarkFixture]


@dataclass(frozen=True)
class SuiteRunConfig:
    agent: str = "opencode"  # opencode | codex | claude
    model: str = ""
    provider_base_url: str = ""
    api_key_file: str = ""
    auth_file: str = ""
    oauth_token_file: str = ""
    agents_md_mode: str = "fixture"  # fixture | none | custom | append
    agents_md_file: str = ""
    profile: str = "pilot"
    image: str = ""
    max_parallel: int = 4
    timeout_seconds: int = 0  # 0 = use fixture default
    label: str = ""


@dataclass
class TaskSuiteResult:
    fixture_id: str
    title: str
    sandbox_id: str
    agent: str
    model: str
    agents_md_mode: str
    public_passed: bool
    hidden_passed: bool
    passed: bool
    wall_seconds: float
    compute_usd: float
    credentials_cleaned: bool
    error: str = ""
    check_details: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_suite(suite_path: Path, repo_root: Path | None = None) -> SuiteDefinition:
    suite_path = suite_path.resolve()
    raw = json.loads(suite_path.read_text(encoding="utf-8"))
    fixtures_base = suite_path.parent.parent  # lab/fixtures/
    fixtures: list[BenchmarkFixture] = []
    for rel in raw.get("fixtures", []):
        fdir = (fixtures_base / rel).resolve()
        fixtures.append(load_fixture(fdir, repo_root=repo_root))
    if not fixtures:
        raise ValueError(f"suite {suite_path} defines no fixtures")
    return SuiteDefinition(
        suite_id=str(raw["suite_id"]),
        title=str(raw.get("title", raw["suite_id"])),
        description=str(raw.get("description", "")),
        fixtures=fixtures,
    )


def _iter_workspace_files(fixture_dir: Path, include_eval: bool) -> list[tuple[str, bytes]]:
    files: list[tuple[str, bytes]] = []
    for path in sorted(fixture_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(fixture_dir).as_posix()
        if "__pycache__/" in rel or rel.endswith(".pyc"):
            continue
        if rel in ("fixture.json", "CLEARANCE.json", "LICENSE"):
            continue
        is_eval = rel == "eval" or rel.startswith("eval/")
        if include_eval and not is_eval:
            continue
        if not include_eval and is_eval:
            continue
        files.append((rel, path.read_bytes()))
    return files


def _build_agent_script(cfg: SuiteRunConfig, prompt: str) -> str:
    quoted_prompt = shlex.quote(prompt)
    agent = cfg.agent.strip().lower()

    lines = [
        "#!/bin/sh",
        "set -eu",
        "export HOME=/workspace/.agent-home",
        "export TMPDIR=/workspace/.agent-home/tmp",
        "export XDG_CONFIG_HOME=/workspace/.agent-home/.config",
        "export XDG_DATA_HOME=/workspace/.agent-home/.local/share",
        "export XDG_CACHE_HOME=/workspace/.agent-home/.cache",
        "mkdir -p \"$HOME\" \"$TMPDIR\" \"$XDG_CONFIG_HOME\" \"$XDG_DATA_HOME\" \"$XDG_CACHE_HOME\"",
        "chmod 700 \"$HOME\"",
        "cleanup() {",
        "  rm -rf /workspace/.agent-home /workspace/.execnox-cred /workspace/.execnox-lab-agent.sh",
        "}",
        "trap cleanup EXIT INT TERM",
    ]

    if agent == "opencode":
        model = cfg.model or "deepseek-v4.1-flash-1214"
        base_url = cfg.provider_base_url or "https://api.openai.com/v1"
        opencode_cfg = json.dumps(
            {
                "$schema": "https://opencode.ai/config.json",
                "provider": {
                    "byok": {
                        "npm": "@ai-sdk/openai-compatible",
                        "name": "BYOK",
                        "options": {"baseURL": base_url, "apiKey": "{env:EXECNOX_BYOK_KEY}"},
                        "models": {model: {"name": model}},
                    }
                },
                "model": f"byok/{model}",
            }
        )
        lines.extend(
            [
                "chmod 600 /workspace/.execnox-cred",
                "EXECNOX_BYOK_KEY=\"$(tr -d '\\r\\n' < /workspace/.execnox-cred)\"",
                "export EXECNOX_BYOK_KEY",
                "mkdir -p \"$XDG_CONFIG_HOME/opencode\"",
                f"cat > \"$XDG_CONFIG_HOME/opencode/opencode.json\" <<'EOF'\n{opencode_cfg}\nEOF",
                f"opencode run {quoted_prompt}",
            ]
        )
    elif agent == "codex":
        model_flag = f"--model {shlex.quote(cfg.model)} " if cfg.model else ""
        if cfg.auth_file:
            lines.extend(
                [
                    "mkdir -p \"$HOME/.codex\"",
                    "chmod 700 \"$HOME/.codex\"",
                    "cp /workspace/.execnox-cred \"$HOME/.codex/auth.json\"",
                    "chmod 600 \"$HOME/.codex/auth.json\"",
                    "rm -f /workspace/.execnox-cred",
                    f"codex exec --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check {model_flag}{quoted_prompt}",
                ]
            )
        else:
            lines.extend(
                [
                    "chmod 600 /workspace/.execnox-cred",
                    "OPENAI_API_KEY=\"$(tr -d '\\r\\n' < /workspace/.execnox-cred)\"",
                    "export OPENAI_API_KEY",
                    "rm -f /workspace/.execnox-cred",
                    f"codex exec --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check {model_flag}{quoted_prompt}",
                ]
            )
    elif agent == "claude":
        model_flag = f"--model {shlex.quote(cfg.model)} " if cfg.model else ""
        env_var = "CLAUDE_CODE_OAUTH_TOKEN" if cfg.oauth_token_file else "ANTHROPIC_API_KEY"
        lines.extend(
            [
                "chmod 600 /workspace/.execnox-cred",
                f"{env_var}=\"$(tr -d '\\r\\n' < /workspace/.execnox-cred)\"",
                f"export {env_var}",
                "rm -f /workspace/.execnox-cred",
                f"claude -p --dangerously-skip-permissions {model_flag}{quoted_prompt}",
            ]
        )
    else:
        raise ValueError(f"unsupported agent: {cfg.agent!r} (expected opencode, codex, or claude)")

    return "\n".join(lines) + "\n"


def _read_credential_bytes(cfg: SuiteRunConfig) -> bytes:
    cred_path = cfg.auth_file or cfg.oauth_token_file or cfg.api_key_file
    if not cred_path:
        raise ValueError("missing credential file (--api-key-file, --auth-file, or --oauth-token-file)")
    p = Path(cred_path).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError(f"credential file not found: {p}")
    return p.read_bytes()


def run_fixture_task(
    client: Any,
    fixture: BenchmarkFixture,
    cfg: SuiteRunConfig,
    *,
    credential_bytes: bytes,
    custom_agents_md: bytes | None = None,
) -> TaskSuiteResult:
    t0 = time.monotonic()
    sb_id = ""
    creds_cleaned = False
    check_details: dict[str, dict[str, Any]] = {}
    public_ok = False
    hidden_ok = False
    compute_usd = 0.0
    error_msg = ""

    timeout = cfg.timeout_seconds if cfg.timeout_seconds > 0 else fixture.timeout_seconds

    try:
        sb = client.create_sandbox(profile=cfg.profile, image=cfg.image or None, wait=True)
        sb_id = str(sb["id"])

        # 1. Upload workspace files strictly excluding eval/
        agents_md_rel = fixture.agents_md_path or "AGENTS.md"
        fixture_agents_bytes: bytes | None = None
        for rel, content in _iter_workspace_files(Path(fixture.root_dir), include_eval=False):
            if rel == agents_md_rel:
                fixture_agents_bytes = content
                continue
            client.upload_file(sb_id, rel, content, mode="0644")

        # Apply AGENTS.md mode (none | fixture | custom | append)
        if cfg.agents_md_mode == "fixture" and fixture_agents_bytes is not None:
            client.upload_file(sb_id, agents_md_rel, fixture_agents_bytes, mode="0644")
        elif cfg.agents_md_mode == "custom" and custom_agents_md is not None:
            client.upload_file(sb_id, agents_md_rel, custom_agents_md, mode="0644")
        elif cfg.agents_md_mode == "append":
            parts = []
            if fixture_agents_bytes:
                parts.append(fixture_agents_bytes.rstrip(b"\n"))
            if custom_agents_md:
                parts.append(custom_agents_md.rstrip(b"\n"))
            if parts:
                client.upload_file(sb_id, agents_md_rel, b"\n\n".join(parts) + b"\n", mode="0644")

        # 2. Initialize baseline git commit inside sandbox
        client.exec_command(
            sb_id,
            [
                "/bin/sh",
                "-c",
                "git init -q && git config user.email lab@execnox.ai && git config user.name 'Execnox Lab' && git add -A && git commit -q -m baseline",
            ],
            cwd="/workspace",
            timeout_seconds=30,
        )

        # 3. Upload ephemeral credentials (0644 API mode -> chmod 600 inside harness) & run agent
        prompt = (
            "Read TASK.md carefully"
            + (" and strictly follow all invariants in AGENTS.md." if cfg.agents_md_mode != "none" else ".")
            + " Fix the implementation so all tests and invariants pass, run the public test suite to verify, and do not add external dependencies."
        )
        script = _build_agent_script(cfg, prompt)
        client.upload_file(sb_id, ".execnox-cred", credential_bytes, mode="0644")
        client.upload_file(sb_id, ".execnox-lab-agent.sh", script.encode("utf-8"), mode="0755")

        agent_res = client.exec_command(
            sb_id,
            ["/bin/sh", "/workspace/.execnox-lab-agent.sh"],
            cwd="/workspace",
            timeout_seconds=timeout,
        )
        check_details["agent"] = {
            "exit_code": agent_res.get("exit_code"),
            "duration_ms": agent_res.get("duration_ms"),
        }

        # 4. Fail-closed credential purge check BEFORE uploading hidden eval/
        verify_clean = client.exec_command(
            sb_id,
            [
                "/bin/sh",
                "-c",
                "test ! -e /workspace/.execnox-cred && test ! -e /workspace/.agent-home && test ! -e /workspace/.execnox-lab-agent.sh",
            ],
            cwd="/workspace",
            timeout_seconds=15,
        )
        creds_cleaned = verify_clean.get("exit_code") == 0
        if not creds_cleaned:
            raise RuntimeError("fail-closed credential cleanup check failed")

        # 5. Upload tamper-proof hidden eval/ files strictly after agent exit
        for rel, content in _iter_workspace_files(Path(fixture.root_dir), include_eval=True):
            client.upload_file(sb_id, rel, content, mode="0644")

        # 6. Run deterministic checks (public + hidden)
        all_public = True
        all_hidden = True
        for chk in fixture.deterministic_checks:
            chk_res = client.exec_command(
                sb_id,
                list(chk.argv),
                cwd="/workspace",
                timeout_seconds=max(90, timeout),
            )
            ok = chk_res.get("exit_code") == 0
            check_details[chk.name] = {
                "passed": ok,
                "exit_code": chk_res.get("exit_code"),
                "stdout_tail": str(chk_res.get("stdout", ""))[-400:],
                "stderr_tail": str(chk_res.get("stderr", ""))[-400:],
            }
            if chk.name.startswith("public"):
                all_public = all_public and ok
            else:
                all_hidden = all_hidden and ok
        public_ok = all_public
        hidden_ok = all_hidden
    except Exception as exc:
        error_msg = str(exc)
    finally:
        if sb_id:
            try:
                client.delete_sandbox(sb_id, sync=True)
            except Exception:
                pass
            try:
                usage = client.list_usage(sandbox_id=sb_id, limit=5)
                recs = usage.get("usage", [])
                if recs:
                    compute_usd = round(int(recs[0].get("estimated_micro_usd", 0)) / 1_000_000.0, 6)
            except Exception:
                pass

    return TaskSuiteResult(
        fixture_id=fixture.fixture_id,
        title=fixture.title,
        sandbox_id=sb_id,
        agent=cfg.agent,
        model=cfg.model or cfg.agent,
        agents_md_mode=cfg.agents_md_mode,
        public_passed=public_ok,
        hidden_passed=hidden_ok,
        passed=public_ok and hidden_ok and creds_cleaned and not error_msg,
        wall_seconds=round(time.monotonic() - t0, 2),
        compute_usd=compute_usd,
        credentials_cleaned=creds_cleaned,
        error=error_msg,
        check_details=check_details,
    )


def render_scorecard_markdown(suite: SuiteDefinition, cfg: SuiteRunConfig, results: list[TaskSuiteResult], total_wall_sec: float) -> str:
    passed = sum(1 for r in results if r.passed)
    pub_passed = sum(1 for r in results if r.public_passed)
    total_usd = sum(r.compute_usd for r in results)
    label = cfg.label or f"{cfg.agent} ({cfg.model or 'default'}) · AGENTS.md={cfg.agents_md_mode}"

    lines = [
        f"# Execnox Lab Scorecard — {suite.title}",
        "",
        f"- **Config:** `{label}`",
        f"- **Agent / Model:** `{cfg.agent}` / `{cfg.model or 'default'}`",
        f"- **AGENTS.md mode:** `{cfg.agents_md_mode}`" + (f" (`{cfg.agents_md_file}`)" if cfg.agents_md_file else ""),
        f"- **Pass Rate (Hidden Invariants):** **{passed} / {len(results)} ({round(100.0 * passed / max(1, len(results)), 1)}%)**",
        f"- **Public Tests Passed:** {pub_passed} / {len(results)}",
        f"- **Parallel Wall Time:** `{round(total_wall_sec, 2)}s` (`max_parallel={cfg.max_parallel}`)",
        f"- **Total Compute Cost:** `${total_usd:.6f}`",
        "",
        "| Task | Public | Hidden | Wall (s) | Compute (USD) | Creds Cleaned | Notes |",
        "|---|:---:|:---:|---:|---:|:---:|---|",
    ]
    for r in results:
        pub_s = "PASS" if r.public_passed else "FAIL"
        hid_s = "PASS" if r.hidden_passed else "FAIL"
        clean_s = "YES" if r.credentials_cleaned else "NO"
        note = r.error[:80] if r.error else ("OK" if r.passed else "invariant failed")
        lines.append(
            f"| `{r.fixture_id}` | {pub_s} | **{hid_s}** | {r.wall_seconds:.1f} | ${r.compute_usd:.6f} | {clean_s} | {note} |"
        )
    return "\n".join(lines) + "\n"


def run_suite(
    client: Any,
    suite: SuiteDefinition,
    cfg: SuiteRunConfig,
    output_dir: Path,
) -> tuple[list[TaskSuiteResult], Path]:
    if cfg.agents_md_mode not in ("fixture", "none", "custom", "append"):
        raise ValueError(f"invalid agents_md_mode: {cfg.agents_md_mode!r}")
    custom_md: bytes | None = None
    if cfg.agents_md_mode in ("custom", "append"):
        if not cfg.agents_md_file:
            raise ValueError(f"agents_md_file is required for mode={cfg.agents_md_mode!r}")
        custom_md = Path(cfg.agents_md_file).expanduser().resolve().read_bytes()

    cred_bytes = _read_credential_bytes(cfg)
    workers = max(1, min(cfg.max_parallel, len(suite.fixtures)))
    t0 = time.monotonic()

    results_by_id: dict[str, TaskSuiteResult] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(
                run_fixture_task,
                client,
                fx,
                cfg,
                credential_bytes=cred_bytes,
                custom_agents_md=custom_md,
            ): fx.fixture_id
            for fx in suite.fixtures
        }
        for fut in as_completed(futs):
            res = fut.result()
            results_by_id[res.fixture_id] = res

    ordered = [results_by_id[fx.fixture_id] for fx in suite.fixtures]
    total_wall = time.monotonic() - t0

    output_dir.mkdir(parents=True, exist_ok=True)
    scorecard_path = output_dir / "SCORECARD.md"
    scorecard_path.write_text(render_scorecard_markdown(suite, cfg, ordered, total_wall), encoding="utf-8")
    (output_dir / "results.json").write_text(
        json.dumps(
            {
                "suite_id": suite.suite_id,
                "config": {
                    "agent": cfg.agent,
                    "model": cfg.model,
                    "agents_md_mode": cfg.agents_md_mode,
                    "profile": cfg.profile,
                    "image": cfg.image,
                    "max_parallel": cfg.max_parallel,
                    "label": cfg.label,
                },
                "total_wall_seconds": round(total_wall, 2),
                "passed": sum(1 for r in ordered if r.passed),
                "total": len(ordered),
                "results": [r.to_dict() for r in ordered],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return ordered, scorecard_path
