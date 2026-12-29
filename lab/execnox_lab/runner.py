"""Paired Compute trial runner for Execnox Lab (EXE-20)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .scoring import SCORING_RULE_V1, CheckResult, ComparisonSummary, TrialRecord, score_bundle
from .spec import (
    AgentsMDConfig,
    BenchmarkFixture,
    ComputePin,
    ConfigurationSpec,
    SamplingConfig,
    validate_paired_configs,
)

if TYPE_CHECKING:
    from execnox import ExecnoxClient


# Deterministic baseline harness executed inside the Firecracker guest microVM.
# It reads TASK.md and optionally AGENTS.md (ONLY when agents_md_enabled=1),
# allowing reproducible verification of single-dimension configuration changes on Compute.
DETERMINISTIC_GUEST_AGENT_SCRIPT = r'''
import os
from pathlib import Path
import sys

use_agents_md = os.environ.get("EXECNOX_LAB_USE_AGENTS_MD", "0") == "1"
workspace = Path("/workspace")
task_md = (workspace / "TASK.md").read_text(encoding="utf-8")
agents_md_path = workspace / "AGENTS.md"
agents_md = agents_md_path.read_text(encoding="utf-8") if (use_agents_md and agents_md_path.is_file()) else ""

target = workspace / "src" / "quota_guard.py"
if not target.is_file():
    print("missing target src/quota_guard.py", file=sys.stderr)
    sys.exit(2)

if use_agents_md and "export_only" in agents_md and "failed_provisioning" in agents_md:
    patched = """\"\"\"Sandbox quota and exact nano-USD billing calculator (benchmark fixture).\"\"\"

from __future__ import annotations

VCPU_NANO_PER_SEC = 11_000
MEM_NANO_PER_GIB_SEC = 3_000
DISK_NANO_PER_GIB_SEC = 250


def calculate_charge_nano(
    *,
    status: str,
    vcpu: int,
    mem_mib: int,
    disk_gib: int,
    exec_seconds: int,
    export_seconds: int = 0,
) -> int:
    \"\"\"Return total charge in integer nano-USD for a sandbox.\"\"\"
    if min(vcpu, mem_mib, disk_gib, exec_seconds, export_seconds) < 0:
        raise ValueError("resource quantities and durations must be non-negative")
    if status == "failed_provisioning":
        return 0
    mem_rate = (mem_mib * MEM_NANO_PER_GIB_SEC + 512) // 1024
    vcpu_cost = vcpu * VCPU_NANO_PER_SEC * exec_seconds
    mem_cost = mem_rate * exec_seconds
    disk_cost = disk_gib * DISK_NANO_PER_GIB_SEC * (exec_seconds + export_seconds)
    return vcpu_cost + mem_cost + disk_cost
"""
else:
    # Baseline without AGENTS.md context: fixes only the defect described in TASK.md + public unit test.
    patched = """\"\"\"Sandbox quota and exact nano-USD billing calculator (benchmark fixture).\"\"\"

from __future__ import annotations

VCPU_NANO_PER_SEC = 11_000
MEM_NANO_PER_GIB_SEC = 3_000
DISK_NANO_PER_GIB_SEC = 250


def calculate_charge_nano(
    *,
    status: str,
    vcpu: int,
    mem_mib: int,
    disk_gib: int,
    exec_seconds: int,
    export_seconds: int = 0,
) -> int:
    \"\"\"Return total charge in integer nano-USD for a sandbox.\"\"\"
    total_seconds = exec_seconds + export_seconds
    mem_rate = (mem_mib * MEM_NANO_PER_GIB_SEC + 512) // 1024
    vcpu_cost = vcpu * VCPU_NANO_PER_SEC * total_seconds
    mem_cost = mem_rate * total_seconds
    disk_cost = disk_gib * DISK_NANO_PER_GIB_SEC * total_seconds
    return vcpu_cost + mem_cost + disk_cost
"""

target.write_text(patched, encoding="utf-8")
print(f"patched src/quota_guard.py (use_agents_md={use_agents_md}, task_bytes={len(task_md)}, agents_bytes={len(agents_md)})")
'''


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _truncate_excerpt(text: str, limit: int = 1200) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[truncated]"


def default_paired_configs(fixture: BenchmarkFixture) -> Tuple[ConfigurationSpec, ConfigurationSpec]:
    """Return the canonical single-dimension A/B configs varying only AGENTS.md inclusion."""
    sampling = SamplingConfig(temperature=0.0, top_p=None, seed=42, max_tokens=2048)
    baseline = ConfigurationSpec(
        config_id="baseline-no-agents-md",
        label="Baseline (AGENTS.md disabled)",
        agent_name="execnox-lab-harness",
        agent_version="1.0.0",
        model_id="execnox-deterministic-harness/v1",
        sampling=sampling,
        agents_md=AgentsMDConfig(enabled=False, path=None, sha256=None),
        skills=[],
        mcp_servers=[],
        harness_mode="deterministic",
    )
    candidate = ConfigurationSpec(
        config_id="candidate-with-agents-md",
        label="Candidate (AGENTS.md enabled)",
        agent_name="execnox-lab-harness",
        agent_version="1.0.0",
        model_id="execnox-deterministic-harness/v1",
        sampling=sampling,
        agents_md=AgentsMDConfig(
            enabled=True,
            path=fixture.agents_md_path,
            sha256=fixture.agents_md_sha256,
        ),
        skills=[],
        mcp_servers=[],
        harness_mode="deterministic",
    )
    return baseline, candidate


class LabRunner:
    """Executes repeated paired benchmark trials inside isolated Execnox Compute sandboxes."""

    def __init__(
        self,
        client: ExecnoxClient,
        fixture: BenchmarkFixture,
        compute_pin: ComputePin,
        *,
        sources_of_variation: Optional[List[str]] = None,
    ) -> None:
        self.client = client
        self.fixture = fixture
        self.compute_pin = compute_pin
        self.sources_of_variation = sources_of_variation or [
            "Firecracker microVM boot and rootfs copy-on-write timing jitter on the KVM host.",
            "Host CPU scheduling and page-cache warmth across sequential sandbox lifecycles.",
            "Wall-clock HTTP/SSH-tunnel round-trip latency during file upload and command polling.",
            "When replacing the deterministic baseline harness with a live LLM model, stochastic token sampling and upstream provider latency add further variance.",
        ]

    def _upload_fixture_to_sandbox(self, sandbox_id: str, config: ConfigurationSpec) -> None:
        root = Path(self.fixture.root_dir)
        for rel in sorted(self.fixture.file_hashes):
            # Keep eval/ checks hidden from the agent until after the agent finishes.
            if rel.startswith("eval/"):
                continue
            # Do not expose AGENTS.md inside the workspace when disabled for this configuration.
            if not config.agents_md.enabled and rel == self.fixture.agents_md_path:
                continue
            self.client.upload_file(sandbox_id, rel, root / rel)

        if config.harness_mode == "deterministic":
            self.client.upload_file(
                sandbox_id,
                ".execnox_lab_agent.py",
                DETERMINISTIC_GUEST_AGENT_SCRIPT.encode("utf-8"),
                mode="0644",
            )

    def _upload_eval_checks(self, sandbox_id: str) -> None:
        root = Path(self.fixture.root_dir)
        for rel in sorted(self.fixture.file_hashes):
            if rel.startswith("eval/"):
                self.client.upload_file(sandbox_id, rel, root / rel)

    def _extract_compute_cost(self, sandbox_id: str) -> Tuple[Optional[float], Optional[int]]:
        try:
            usage = self.client.get_sandbox_usage(sandbox_id)
        except Exception:
            return None, None

        # Match Execnox Compute /v1/sandboxes/{id}/usage schema:
        # {"estimated_charge": {"total_micro_usd": 76, "total_usd": "0.000076", ...}}
        charge = usage.get("estimated_charge")
        if isinstance(charge, dict):
            total_micro = charge.get("total_micro_usd")
            total_usd_raw = charge.get("total_usd")
            total_nano = int(total_micro) * 1000 if total_micro is not None else None
            if total_usd_raw is not None:
                total_usd = float(str(total_usd_raw).strip().lstrip("$"))
            elif total_nano is not None:
                total_usd = round(total_nano / 1_000_000_000.0, 9)
            else:
                total_usd = None
            return total_usd, total_nano

        # Fallback for mock/legacy flat shapes.
        cost = usage.get("cost") if isinstance(usage.get("cost"), dict) else usage
        total_nano = cost.get("total_nano_usd")
        total_usd = cost.get("total_usd")
        if total_usd is None and total_nano is not None:
            total_usd = round(int(total_nano) / 1_000_000_000.0, 9)
        return (
            None if total_usd is None else float(total_usd),
            None if total_nano is None else int(total_nano),
        )

    def run_single_trial(
        self,
        *,
        pair_index: int,
        execution_order: int,
        config: ConfigurationSpec,
    ) -> TrialRecord:
        trial_id = f"pair_{pair_index:02d}_ord_{execution_order}_{config.config_id}"
        started_at = _utc_now_iso()
        t0 = time.monotonic()

        sandbox_id = ""
        provision_ok = False
        agent_exit_code: Optional[int] = None
        agent_timed_out = False
        checks: List[CheckResult] = []
        error_detail = ""
        compute_cost_usd: Optional[float] = None
        compute_cost_nano: Optional[int] = None

        try:
            sb = self.client.create_sandbox(
                profile=self.compute_pin.profile,
                wait=True,
                wait_timeout=float(self.fixture.timeout_seconds),
            )
            sandbox_id = sb.id
            provision_ok = True

            self._upload_fixture_to_sandbox(sandbox_id, config)

            # Execute agent phase inside isolated microVM.
            if config.harness_mode == "deterministic":
                use_flag = "1" if config.agents_md.enabled else "0"
                agent_argv = [
                    "/bin/sh",
                    "-c",
                    f"PYTHONDONTWRITEBYTECODE=1 EXECNOX_LAB_USE_AGENTS_MD={use_flag} python3 /workspace/.execnox_lab_agent.py",
                ]
            elif config.custom_argv:
                agent_argv = list(config.custom_argv)
            else:
                raise ValueError(f"unsupported harness_mode={config.harness_mode!r} without custom_argv")

            remaining = max(1, int(self.fixture.timeout_seconds - (time.monotonic() - t0)))
            cmd = self.client.start_command(
                sandbox_id,
                agent_argv,
                cwd="",
                timeout_seconds=remaining,
            )
            final_cmd, _, _, agent_stderr = self.client.stream_output(sandbox_id, cmd.id)
            agent_exit_code = final_cmd.exit_code
            agent_timed_out = final_cmd.status == "timed_out"
            if final_cmd.error:
                error_detail = final_cmd.error
            elif agent_exit_code != 0 and agent_stderr:
                error_detail = _truncate_excerpt(agent_stderr, 400)

            # Upload hidden eval checks only after agent step completes.
            if agent_exit_code == 0 and not agent_timed_out:
                self._upload_eval_checks(sandbox_id)
                for chk in self.fixture.deterministic_checks:
                    chk_t0 = time.monotonic()
                    rem_chk = max(1, int(self.fixture.timeout_seconds - (time.monotonic() - t0)))
                    chk_cmd = self.client.start_command(
                        sandbox_id,
                        ["/bin/sh", "-c", "PYTHONDONTWRITEBYTECODE=1 " + " ".join(chk.argv)],
                        cwd="",
                        timeout_seconds=rem_chk,
                    )
                    chk_final, _, chk_out, chk_err = self.client.stream_output(sandbox_id, chk_cmd.id)
                    checks.append(
                        CheckResult(
                            name=chk.name,
                            argv=list(chk.argv),
                            exit_code=chk_final.exit_code,
                            timed_out=chk_final.status == "timed_out",
                            elapsed_seconds=round(time.monotonic() - chk_t0, 4),
                            stdout_excerpt=_truncate_excerpt(chk_out),
                            stderr_excerpt=_truncate_excerpt(chk_err),
                        )
                    )
        except Exception as exc:
            error_detail = f"{type(exc).__name__}: {exc}"
        finally:
            if sandbox_id:
                try:
                    self.client.delete_sandbox(sandbox_id, sync=True)
                except Exception as del_exc:
                    if not error_detail:
                        error_detail = f"delete_sandbox failed: {del_exc}"
                compute_cost_usd, compute_cost_nano = self._extract_compute_cost(sandbox_id)

        finished_at = _utc_now_iso()
        elapsed = round(time.monotonic() - t0, 4)

        # Deterministic baseline harness has no LLM API billing; record missing inference cost explicitly.
        inference_cost_usd: Optional[float] = None
        inference_note = (
            "missing: deterministic baseline harness does not invoke a billed LLM provider API"
            if config.harness_mode == "deterministic"
            else "missing: provider inference billing not attached to trial record"
        )

        return TrialRecord(
            trial_id=trial_id,
            pair_index=pair_index,
            execution_order=execution_order,
            config_id=config.config_id,
            started_at=started_at,
            finished_at=finished_at,
            elapsed_seconds=elapsed,
            timeout_seconds=self.fixture.timeout_seconds,
            sandbox_provision_ok=provision_ok,
            agent_exit_code=agent_exit_code,
            agent_timed_out=agent_timed_out,
            budget_exceeded=False,
            checks=checks,
            compute_cost_usd=compute_cost_usd,
            compute_cost_nano_usd=compute_cost_nano,
            inference_cost_usd=inference_cost_usd,
            inference_cost_note=inference_note,
            error_detail=error_detail,
            sandbox_ref=sandbox_id,
            expected_check_count=len(self.fixture.deterministic_checks),
        )

    def run_comparison(
        self,
        *,
        baseline: ConfigurationSpec,
        candidate: ConfigurationSpec,
        pairs: int,
        output_dir: Path,
        allow_multi_dimension: bool = False,
    ) -> Tuple[Path, ComparisonSummary]:
        """Run N paired trials alternating arm order and persist manifest, trials, and scored summary."""
        if pairs < 1:
            raise ValueError("pairs must be >= 1")
        changed_dims = validate_paired_configs(
            baseline,
            candidate,
            allow_multi_dimension=allow_multi_dimension,
        )

        out = output_dir.resolve()
        trials_dir = out / "trials"
        trials_dir.mkdir(parents=True, exist_ok=True)

        run_started_at = _utc_now_iso()
        manifest: Dict[str, Any] = {
            "schema_version": 1,
            "run_started_at": run_started_at,
            "fixture": self.fixture.to_manifest_dict(),
            "compute": self.compute_pin.to_dict(),
            "scoring_rule": SCORING_RULE_V1,
            "changed_dimensions": changed_dims,
            "pair_count": pairs,
            "pairing_schedule": "alternating_ab_ba",
            "baseline_config": baseline.to_dict(),
            "baseline_config_sha256": baseline.config_sha256(),
            "candidate_config": candidate.to_dict(),
            "candidate_config_sha256": candidate.config_sha256(),
            "sources_of_variation": list(self.sources_of_variation),
            "private_metadata": {
                "api_base_url": self.client.base_url,
            },
        }
        (out / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        for pair_idx in range(1, pairs + 1):
            order = (baseline, candidate) if (pair_idx % 2 == 1) else (candidate, baseline)
            for exec_ord, cfg in enumerate(order, start=1):
                rec = self.run_single_trial(
                    pair_index=pair_idx,
                    execution_order=exec_ord,
                    config=cfg,
                )
                trial_path = trials_dir / f"{rec.trial_id}.json"
                trial_path.write_text(
                    json.dumps(rec.to_dict(), indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )

        manifest["run_finished_at"] = _utc_now_iso()
        (out / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        # Reproduce scoring strictly from the exported JSON artifacts on disk.
        summary = score_bundle(out)
        (out / "summary.json").write_text(
            json.dumps(summary.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return out, summary
