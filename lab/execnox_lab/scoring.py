"""Deterministic scoring rule v1 and pure-function artifact rescoring (EXE-19, EXE-20)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import statistics
from typing import Any, Dict, List, Optional, Tuple


SCORING_RULE_V1: Dict[str, Any] = {
    "scoring_version": "v1",
    "success_rule": (
        "A trial passes if and only if sandbox provisioning succeeds, the agent step "
        "completes without harness/sandbox/budget errors, elapsed_seconds <= timeout_seconds, "
        "no command times out, and every pinned deterministic check exits with code 0."
    ),
    "timeout_rule": (
        "Any trial whose agent command or deterministic check exceeds timeout_seconds or "
        "reports timed_out=true is classified as failure_category='timeout' (passed=false). "
        "Elapsed time and incurred Compute cost are retained in the trial record."
    ),
    "missing_cost_rule": (
        "Compute cost (from /v1/sandboxes/{id}/usage) and inference cost (from model provider "
        "billing, if applicable) are tracked separately. Missing costs are represented explicitly "
        "as null (never coerced to 0.0). If any trial has inference_cost_usd=null, aggregate "
        "inference_cost_usd and total_cost_usd report null alongside missing_inference_cost_trials."
    ),
    "failure_categories": [
        "pass",
        "check_failed",
        "timeout",
        "sandbox_error",
        "harness_error",
        "budget_exceeded",
    ],
}

FAILURE_CATEGORIES = tuple(SCORING_RULE_V1["failure_categories"])


@dataclass(frozen=True)
class CheckResult:
    name: str
    argv: List[str]
    exit_code: Optional[int]
    timed_out: bool
    elapsed_seconds: float
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "CheckResult":
        return cls(
            name=str(d["name"]),
            argv=[str(x) for x in d["argv"]],
            exit_code=None if d.get("exit_code") is None else int(d["exit_code"]),
            timed_out=bool(d.get("timed_out", False)),
            elapsed_seconds=float(d.get("elapsed_seconds", 0.0)),
            stdout_excerpt=str(d.get("stdout_excerpt", "")),
            stderr_excerpt=str(d.get("stderr_excerpt", "")),
        )


@dataclass(frozen=True)
class TrialRecord:
    trial_id: str
    pair_index: int
    execution_order: int
    config_id: str
    started_at: str
    finished_at: str
    elapsed_seconds: float
    timeout_seconds: int
    sandbox_provision_ok: bool
    agent_exit_code: Optional[int]
    agent_timed_out: bool
    budget_exceeded: bool
    checks: List[CheckResult]
    compute_cost_usd: Optional[float]
    compute_cost_nano_usd: Optional[int]
    inference_cost_usd: Optional[float]
    inference_cost_note: str
    error_detail: str = ""
    sandbox_ref: str = ""
    expected_check_count: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["checks"] = [c.to_dict() for c in self.checks]
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TrialRecord":
        return cls(
            trial_id=str(d["trial_id"]),
            pair_index=int(d["pair_index"]),
            execution_order=int(d["execution_order"]),
            config_id=str(d["config_id"]),
            started_at=str(d.get("started_at", "")),
            finished_at=str(d.get("finished_at", "")),
            elapsed_seconds=float(d["elapsed_seconds"]),
            timeout_seconds=int(d["timeout_seconds"]),
            sandbox_provision_ok=bool(d["sandbox_provision_ok"]),
            agent_exit_code=None if d.get("agent_exit_code") is None else int(d["agent_exit_code"]),
            agent_timed_out=bool(d.get("agent_timed_out", False)),
            budget_exceeded=bool(d.get("budget_exceeded", False)),
            checks=[CheckResult.from_dict(c) for c in d.get("checks", [])],
            compute_cost_usd=None if d.get("compute_cost_usd") is None else float(d["compute_cost_usd"]),
            compute_cost_nano_usd=(
                None if d.get("compute_cost_nano_usd") is None else int(d["compute_cost_nano_usd"])
            ),
            inference_cost_usd=(
                None if d.get("inference_cost_usd") is None else float(d["inference_cost_usd"])
            ),
            inference_cost_note=str(d.get("inference_cost_note", "")),
            error_detail=str(d.get("error_detail", "")),
            sandbox_ref=str(d.get("sandbox_ref", "")),
            expected_check_count=(
                None if d.get("expected_check_count") is None else int(d["expected_check_count"])
            ),
        )


def classify_trial(trial: TrialRecord) -> Tuple[bool, str]:
    """Deterministically classify a trial under SCORING_RULE_V1."""
    if not trial.sandbox_provision_ok:
        return False, "sandbox_error"
    if trial.budget_exceeded:
        return False, "budget_exceeded"
    if trial.agent_timed_out or any(c.timed_out for c in trial.checks):
        return False, "timeout"
    if trial.elapsed_seconds > float(trial.timeout_seconds):
        return False, "timeout"
    if trial.agent_exit_code is None or trial.agent_exit_code != 0:
        return False, "harness_error"
    if not trial.checks:
        return False, "harness_error"
    if trial.expected_check_count is not None and len(trial.checks) != trial.expected_check_count:
        return False, "harness_error"
    if any(c.exit_code != 0 for c in trial.checks):
        return False, "check_failed"
    return True, "pass"


@dataclass(frozen=True)
class ConfigSummary:
    config_id: str
    trial_count: int
    pass_count: int
    success_rate: float
    failure_categories: Dict[str, int]
    elapsed_seconds_min: float
    elapsed_seconds_median: float
    elapsed_seconds_mean: float
    elapsed_seconds_max: float
    elapsed_seconds_stdev: float
    compute_cost_usd_total: Optional[float]
    compute_cost_usd_mean: Optional[float]
    compute_cost_nano_usd_total: Optional[int]
    missing_compute_cost_trials: int
    inference_cost_usd_total: Optional[float]
    inference_cost_usd_mean: Optional[float]
    missing_inference_cost_trials: int
    total_cost_usd_total: Optional[float]
    total_cost_usd_mean: Optional[float]
    missing_total_cost_trials: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ComparisonSummary:
    scoring_version: str
    fixture_id: str
    fixture_version: str
    fixture_tree_sha256: str
    changed_dimensions: List[str]
    pair_count: int
    baseline_config_id: str
    candidate_config_id: str
    configs: Dict[str, ConfigSummary]
    success_rate_delta: float
    median_elapsed_delta_seconds: float
    paired_wins: Dict[str, int]
    score_digest: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scoring_version": self.scoring_version,
            "fixture_id": self.fixture_id,
            "fixture_version": self.fixture_version,
            "fixture_tree_sha256": self.fixture_tree_sha256,
            "changed_dimensions": list(self.changed_dimensions),
            "pair_count": self.pair_count,
            "baseline_config_id": self.baseline_config_id,
            "candidate_config_id": self.candidate_config_id,
            "configs": {k: v.to_dict() for k, v in sorted(self.configs.items())},
            "success_rate_delta": self.success_rate_delta,
            "median_elapsed_delta_seconds": self.median_elapsed_delta_seconds,
            "paired_wins": dict(self.paired_wins),
            "score_digest": self.score_digest,
        }


def _round6(val: float) -> float:
    return round(val, 6)


def _summarize_config(config_id: str, trials: List[TrialRecord]) -> ConfigSummary:
    if not trials:
        raise ValueError(f"no trials found for config_id={config_id!r}")

    categories: Dict[str, int] = {cat: 0 for cat in FAILURE_CATEGORIES}
    pass_count = 0
    elapsed_vals: List[float] = []

    compute_usd_vals: List[float] = []
    compute_nano_vals: List[int] = []
    missing_compute = 0

    inference_usd_vals: List[float] = []
    missing_inference = 0

    total_usd_vals: List[float] = []
    missing_total = 0

    for t in trials:
        passed, cat = classify_trial(t)
        categories[cat] = categories.get(cat, 0) + 1
        if passed:
            pass_count += 1
        elapsed_vals.append(float(t.elapsed_seconds))

        if t.compute_cost_usd is None:
            missing_compute += 1
        else:
            compute_usd_vals.append(float(t.compute_cost_usd))
            if t.compute_cost_nano_usd is not None:
                compute_nano_vals.append(int(t.compute_cost_nano_usd))

        if t.inference_cost_usd is None:
            missing_inference += 1
        else:
            inference_usd_vals.append(float(t.inference_cost_usd))

        if t.compute_cost_usd is None or t.inference_cost_usd is None:
            missing_total += 1
        else:
            total_usd_vals.append(float(t.compute_cost_usd) + float(t.inference_cost_usd))

    n = len(trials)
    stdev = statistics.stdev(elapsed_vals) if n >= 2 else 0.0

    # Strict missing-cost rule: never fabricate totals when any trial is missing that cost component.
    compute_total = _round6(sum(compute_usd_vals)) if missing_compute == 0 else None
    compute_mean = _round6(sum(compute_usd_vals) / n) if missing_compute == 0 else None
    compute_nano_total = sum(compute_nano_vals) if (missing_compute == 0 and len(compute_nano_vals) == n) else None

    inference_total = _round6(sum(inference_usd_vals)) if missing_inference == 0 else None
    inference_mean = _round6(sum(inference_usd_vals) / n) if missing_inference == 0 else None

    total_total = _round6(sum(total_usd_vals)) if missing_total == 0 else None
    total_mean = _round6(sum(total_usd_vals) / n) if missing_total == 0 else None

    return ConfigSummary(
        config_id=config_id,
        trial_count=n,
        pass_count=pass_count,
        success_rate=_round6(pass_count / n),
        failure_categories=categories,
        elapsed_seconds_min=_round6(min(elapsed_vals)),
        elapsed_seconds_median=_round6(statistics.median(elapsed_vals)),
        elapsed_seconds_mean=_round6(statistics.mean(elapsed_vals)),
        elapsed_seconds_max=_round6(max(elapsed_vals)),
        elapsed_seconds_stdev=_round6(stdev),
        compute_cost_usd_total=compute_total,
        compute_cost_usd_mean=compute_mean,
        compute_cost_nano_usd_total=compute_nano_total,
        missing_compute_cost_trials=missing_compute,
        inference_cost_usd_total=inference_total,
        inference_cost_usd_mean=inference_mean,
        missing_inference_cost_trials=missing_inference,
        total_cost_usd_total=total_total,
        total_cost_usd_mean=total_mean,
        missing_total_cost_trials=missing_total,
    )


def score_trials(
    *,
    manifest: Dict[str, Any],
    trials: List[TrialRecord],
) -> ComparisonSummary:
    """Pure deterministic scorer over manifest + trial records."""
    baseline_id = str(manifest["baseline_config"]["config_id"])
    candidate_id = str(manifest["candidate_config"]["config_id"])
    by_config: Dict[str, List[TrialRecord]] = {baseline_id: [], candidate_id: []}
    by_pair: Dict[int, Dict[str, TrialRecord]] = {}

    for t in sorted(trials, key=lambda x: (x.pair_index, x.execution_order, x.trial_id)):
        if t.config_id not in by_config:
            raise ValueError(f"trial {t.trial_id} references unknown config_id {t.config_id!r}")
        by_config[t.config_id].append(t)
        by_pair.setdefault(t.pair_index, {})[t.config_id] = t

    if len(by_config[baseline_id]) != len(by_config[candidate_id]):
        raise ValueError(
            f"unbalanced paired trials: {baseline_id}={len(by_config[baseline_id])} "
            f"vs {candidate_id}={len(by_config[candidate_id])}"
        )

    baseline_summary = _summarize_config(baseline_id, by_config[baseline_id])
    candidate_summary = _summarize_config(candidate_id, by_config[candidate_id])

    paired_wins = {
        "candidate_only_pass": 0,
        "baseline_only_pass": 0,
        "both_pass": 0,
        "both_fail": 0,
    }
    for pair_idx in sorted(by_pair):
        pair_map = by_pair[pair_idx]
        if baseline_id not in pair_map or candidate_id not in pair_map:
            raise ValueError(f"incomplete pair {pair_idx}")
        b_pass, _ = classify_trial(pair_map[baseline_id])
        c_pass, _ = classify_trial(pair_map[candidate_id])
        if c_pass and not b_pass:
            paired_wins["candidate_only_pass"] += 1
        elif b_pass and not c_pass:
            paired_wins["baseline_only_pass"] += 1
        elif b_pass and c_pass:
            paired_wins["both_pass"] += 1
        else:
            paired_wins["both_fail"] += 1

    success_delta = _round6(candidate_summary.success_rate - baseline_summary.success_rate)
    median_delta = _round6(
        candidate_summary.elapsed_seconds_median - baseline_summary.elapsed_seconds_median
    )

    payload_for_digest = {
        "scoring_version": SCORING_RULE_V1["scoring_version"],
        "fixture_id": str(manifest["fixture"]["fixture_id"]),
        "fixture_version": str(manifest["fixture"]["fixture_version"]),
        "fixture_tree_sha256": str(manifest["fixture"]["fixture_tree_sha256"]),
        "changed_dimensions": list(manifest["changed_dimensions"]),
        "pair_count": len(by_pair),
        "baseline_config_id": baseline_id,
        "candidate_config_id": candidate_id,
        "configs": {
            baseline_id: baseline_summary.to_dict(),
            candidate_id: candidate_summary.to_dict(),
        },
        "success_rate_delta": success_delta,
        "median_elapsed_delta_seconds": median_delta,
        "paired_wins": paired_wins,
    }
    canonical = json.dumps(payload_for_digest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()

    return ComparisonSummary(
        scoring_version=payload_for_digest["scoring_version"],
        fixture_id=payload_for_digest["fixture_id"],
        fixture_version=payload_for_digest["fixture_version"],
        fixture_tree_sha256=payload_for_digest["fixture_tree_sha256"],
        changed_dimensions=payload_for_digest["changed_dimensions"],
        pair_count=payload_for_digest["pair_count"],
        baseline_config_id=baseline_id,
        candidate_config_id=candidate_id,
        configs={
            baseline_id: baseline_summary,
            candidate_id: candidate_summary,
        },
        success_rate_delta=success_delta,
        median_elapsed_delta_seconds=median_delta,
        paired_wins=paired_wins,
        score_digest=digest,
    )


def score_bundle(bundle_dir: Path) -> ComparisonSummary:
    """Reproduce scoring strictly from exported immutable JSON artifacts in bundle_dir."""
    root = bundle_dir.resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        manifest_path = root / "PUBLIC_MANIFEST.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"missing manifest.json or PUBLIC_MANIFEST.json in {root}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    trials_dir = root / "trials"
    if not trials_dir.is_dir():
        raise FileNotFoundError(f"missing trials/ directory in {root}")

    trial_files = sorted(trials_dir.glob("*.json"))
    if not trial_files:
        raise ValueError(f"no trial JSON artifacts found in {trials_dir}")

    trials = [TrialRecord.from_dict(json.loads(p.read_text(encoding="utf-8"))) for p in trial_files]
    return score_trials(manifest=manifest, trials=trials)
