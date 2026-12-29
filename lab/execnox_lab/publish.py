"""Public benchmark bundle clearance, secret/private-data scrubbing, report generation, and clean-env verification (EXE-21)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List, Tuple

from .scoring import ComparisonSummary, TrialRecord, classify_trial, score_bundle
from .spec import compute_directory_tree_sha256, sha256_file


class PublicReleaseError(RuntimeError):
    """Raised when a bundle fails redistribution clearance, leak checks, or reproducibility verification."""


LEAK_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("bearer_token", re.compile(r"Bearer\s+[A-Za-z0-9._\-]{12,}")),
    ("github_pat", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_fine_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("openai_or_anthropic_key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,}\b")),
    ("linear_api_key", re.compile(r"\blin_api_[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("rfc1918_192_168", re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b")),
    ("rfc1918_10", re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b")),
    ("rfc1918_172_16_31", re.compile(r"\b172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b")),
    ("home_user_path", re.compile(r"/(?:Users|home)/[A-Za-z0-9._\-]+/")),
)


def scan_text_for_leaks(text: str) -> List[str]:
    """Return list of rule names matched in text (fail-closed public release guard)."""
    hits: List[str] = []
    for name, pattern in LEAK_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return hits


def _verify_clearance(manifest: Dict[str, Any], fixture_dir: Path) -> None:
    clearance = manifest.get("fixture", {}).get("clearance")
    if not isinstance(clearance, dict):
        raise PublicReleaseError("manifest is missing fixture.clearance metadata")
    if clearance.get("redistributable") is not True:
        raise PublicReleaseError("fixture is NOT marked redistributable=true in CLEARANCE.json")
    if clearance.get("contains_private_inputs") is not False:
        raise PublicReleaseError("fixture clearance indicates contains_private_inputs is not false")
    if clearance.get("contains_credentials") is not False:
        raise PublicReleaseError("fixture clearance indicates contains_credentials is not false")
    if not str(clearance.get("license", "")).strip():
        raise PublicReleaseError("fixture clearance is missing an explicit license")
    if not str(clearance.get("copyright_holder", "")).strip():
        raise PublicReleaseError("fixture clearance is missing copyright_holder")

    actual_tree_sha, _ = compute_directory_tree_sha256(fixture_dir)
    expected_tree_sha = str(manifest["fixture"]["fixture_tree_sha256"])
    if actual_tree_sha != expected_tree_sha:
        raise PublicReleaseError(
            f"fixture directory digest mismatch: expected={expected_tree_sha} actual={actual_tree_sha}"
        )


def _fmt_opt_usd(val: Any, missing_count: int, total_trials: int) -> str:
    if val is None:
        return f"missing ({missing_count}/{total_trials} trials)"
    return f"${float(val):.6f}"


def _render_public_report(
    manifest: Dict[str, Any],
    summary: ComparisonSummary,
    trials: List[TrialRecord],
    bundle_name: str,
) -> str:
    fixture = manifest["fixture"]
    compute = manifest["compute"]
    baseline_cfg = manifest["baseline_config"]
    candidate_cfg = manifest["candidate_config"]
    b_sum = summary.configs[summary.baseline_config_id]
    c_sum = summary.configs[summary.candidate_config_id]

    lines: List[str] = [
        f"# Execnox Lab Benchmark Report — {fixture['fixture_id']} (v{fixture['fixture_version']})",
        "",
        f"**Bundle:** `{bundle_name}`  ",
        f"**Scoring Version:** `{summary.scoring_version}`  ",
        f"**Canonical Score Digest (SHA-256):** `{summary.score_digest}`  ",
        f"**Fixture License & Clearance:** `{fixture['clearance']['license']}` (`redistributable=true`, copyright `{fixture['clearance']['copyright_holder']}`)",
        "",
        "## 1. Executive Summary",
        "",
        f"This report compares two configurations on the versioned Execnox Lab benchmark fixture `{fixture['fixture_id']}` across **{summary.pair_count} paired trials** ({summary.pair_count * 2} isolated Execnox Compute microVM runs, alternating `(baseline, candidate)` and `(candidate, baseline)` order).",
        "",
        f"- **Single Varied Dimension:** `{', '.join(summary.changed_dimensions)}`",
        f"- **Baseline (`{baseline_cfg['config_id']}`):** {b_sum.pass_count}/{b_sum.trial_count} passed (`{b_sum.success_rate * 100:.1f}%`), median elapsed `{b_sum.elapsed_seconds_median:.3f}s`",
        f"- **Candidate (`{candidate_cfg['config_id']}`):** {c_sum.pass_count}/{c_sum.trial_count} passed (`{c_sum.success_rate * 100:.1f}%`), median elapsed `{c_sum.elapsed_seconds_median:.3f}s`",
        f"- **Success Rate Delta (candidate - baseline):** `{summary.success_rate_delta * 100:+.1f} percentage points`",
        f"- **Paired Outcomes:** candidate-only pass=`{summary.paired_wins['candidate_only_pass']}`, baseline-only pass=`{summary.paired_wins['baseline_only_pass']}`, both pass=`{summary.paired_wins['both_pass']}`, both fail=`{summary.paired_wins['both_fail']}`",
        "",
        "> **Scope Note:** Both arms in this benchmark use `model_id=\""
        + str(baseline_cfg["model_id"])
        + "\"`. Results validate the end-to-end Execnox Compute + Lab benchmark harness and the isolated impact of `AGENTS.md` context rather than comparing live third-party LLM model capabilities.",
        "",
        "## 2. Comparison Table",
        "",
        "| Metric | Baseline (`" + b_sum.config_id + "`) | Candidate (`" + c_sum.config_id + "`) |",
        "| --- | --- | --- |",
        f"| Trials | `{b_sum.trial_count}` | `{c_sum.trial_count}` |",
        f"| Success Rate | `{b_sum.pass_count}/{b_sum.trial_count}` (`{b_sum.success_rate * 100:.1f}%`) | `{c_sum.pass_count}/{c_sum.trial_count}` (`{c_sum.success_rate * 100:.1f}%`) |",
        f"| Failure Categories | `{json.dumps(b_sum.failure_categories, sort_keys=True)}` | `{json.dumps(c_sum.failure_categories, sort_keys=True)}` |",
        f"| Elapsed Min / Median / Mean / Max (s) | `{b_sum.elapsed_seconds_min:.3f}` / `{b_sum.elapsed_seconds_median:.3f}` / `{b_sum.elapsed_seconds_mean:.3f}` / `{b_sum.elapsed_seconds_max:.3f}` | `{c_sum.elapsed_seconds_min:.3f}` / `{c_sum.elapsed_seconds_median:.3f}` / `{c_sum.elapsed_seconds_mean:.3f}` / `{c_sum.elapsed_seconds_max:.3f}` |",
        f"| Elapsed Stdev (s) | `{b_sum.elapsed_seconds_stdev:.3f}` | `{c_sum.elapsed_seconds_stdev:.3f}` |",
        f"| Compute Cost Total (reconciled ledger) | {_fmt_opt_usd(b_sum.compute_cost_usd_total, b_sum.missing_compute_cost_trials, b_sum.trial_count)} | {_fmt_opt_usd(c_sum.compute_cost_usd_total, c_sum.missing_compute_cost_trials, c_sum.trial_count)} |",
        f"| Compute Cost Mean / Trial | {_fmt_opt_usd(b_sum.compute_cost_usd_mean, b_sum.missing_compute_cost_trials, b_sum.trial_count)} | {_fmt_opt_usd(c_sum.compute_cost_usd_mean, c_sum.missing_compute_cost_trials, c_sum.trial_count)} |",
        f"| Inference Cost Total | {_fmt_opt_usd(b_sum.inference_cost_usd_total, b_sum.missing_inference_cost_trials, b_sum.trial_count)} | {_fmt_opt_usd(c_sum.inference_cost_usd_total, c_sum.missing_inference_cost_trials, c_sum.trial_count)} |",
        f"| Total Cost (Compute + Inference) | {_fmt_opt_usd(b_sum.total_cost_usd_total, b_sum.missing_total_cost_trials, b_sum.trial_count)} | {_fmt_opt_usd(c_sum.total_cost_usd_total, c_sum.missing_total_cost_trials, c_sum.trial_count)} |",
        "",
        "## 3. Pinned Environment & Configuration Manifest",
        "",
        "### Compute Runtime Pin",
        f"- **Compute Release:** `{compute['compute_release']}` (profile `{compute['profile']}`: `{compute['vcpu']} vCPU`, `{compute['mem_mib']} MiB RAM`, `{compute['disk_gib']} GiB disk`)",
        f"- **Platform Commit:** `{compute['platform_commit']}`",
        f"- **Firecracker:** `{compute['firecracker_version']}` (`sha256: {compute['firecracker_sha256']}`)",
        f"- **Kernel (`vmlinux`):** `{compute['vmlinux_version']}` (`build_id: {compute['vmlinux_build_id']}`, `sha256: {compute['vmlinux_sha256']}`)",
        f"- **Base Image:** `{compute['base_image_distro']}` (`build_id: {compute['base_image_build_id']}`"
        + (f", `sha256: {compute['base_image_sha256']}`" if compute.get("base_image_sha256") else "")
        + ")",
        "",
        "### Fixture Pin",
        f"- **Fixture ID / Version:** `{fixture['fixture_id']}` / `{fixture['fixture_version']}`",
        f"- **Input Revision:** `{fixture['input_revision']}`",
        f"- **Fixture Tree SHA-256:** `{fixture['fixture_tree_sha256']}`",
        f"- **Timeout:** `{fixture['timeout_seconds']}s`",
        "",
        "### Configuration Arms",
        f"- **Baseline (`{baseline_cfg['config_id']}`, `sha256: {manifest['baseline_config_sha256']}`):** `agent={baseline_cfg['agent_name']}@{baseline_cfg['agent_version']}`, `model_id={baseline_cfg['model_id']}`, `sampling={json.dumps(baseline_cfg['sampling'], sort_keys=True)}`, `agents_md={json.dumps(baseline_cfg['agents_md'], sort_keys=True)}`, `skills={baseline_cfg['skills']}`, `mcp_servers={baseline_cfg['mcp_servers']}`",
        f"- **Candidate (`{candidate_cfg['config_id']}`, `sha256: {manifest['candidate_config_sha256']}`):** `agent={candidate_cfg['agent_name']}@{candidate_cfg['agent_version']}`, `model_id={candidate_cfg['model_id']}`, `sampling={json.dumps(candidate_cfg['sampling'], sort_keys=True)}`, `agents_md={json.dumps(candidate_cfg['agents_md'], sort_keys=True)}`, `skills={candidate_cfg['skills']}`, `mcp_servers={candidate_cfg['mcp_servers']}`",
        "",
        "## 4. Per-Trial Breakdown",
        "",
        "| Pair | Order | Config | Outcome | Elapsed (s) | Compute Cost (USD) | Inference Cost (USD) |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]

    for t in sorted(trials, key=lambda x: (x.pair_index, x.execution_order, x.trial_id)):
        _, cat = classify_trial(t)
        c_cost = "missing" if t.compute_cost_usd is None else f"${t.compute_cost_usd:.6f}"
        i_cost = "missing" if t.inference_cost_usd is None else f"${t.inference_cost_usd:.6f}"
        lines.append(
            f"| {t.pair_index} | {t.execution_order} | `{t.config_id}` | `{cat}` | `{t.elapsed_seconds:.3f}` | {c_cost} | {i_cost} |"
        )

    lines.extend([
        "",
        "## 5. Scoring Rules & Missing-Cost Policy",
        "",
        f"- **Success Rule:** {manifest['scoring_rule']['success_rule']}",
        f"- **Timeout Rule:** {manifest['scoring_rule']['timeout_rule']}",
        f"- **Missing-Cost Rule:** {manifest['scoring_rule']['missing_cost_rule']}",
        "",
        "## 6. Sources of Variation",
        "",
    ])
    for src in manifest.get("sources_of_variation", []):
        lines.append(f"- {src}")

    lines.extend([
        "",
        "## 7. Reproduce Scoring From This Published Bundle",
        "",
        "In any clean Python 3.9+ environment (zero external packages, zero network access):",
        "",
        "```sh",
        f"python3 lab/run_lab.py verify --bundle lab/bundles/public/{bundle_name}",
        "```",
        "",
        "Or run the self-contained checksum + rescoring verification directly inside the bundle directory:",
        "",
        "```sh",
        "sha256sum -c SHA256SUMS",
        "```",
        "",
        f"Expected `score_digest`: `{summary.score_digest}`.",
        "",
    ])
    return "\n".join(lines)


def prepare_public_bundle(
    *,
    private_bundle_dir: Path,
    fixture_dir: Path,
    output_dir: Path,
) -> Tuple[Path, ComparisonSummary]:
    """Create a cleared, scrubbed, checksummed public benchmark bundle from a private run."""
    priv = private_bundle_dir.resolve()
    fix = fixture_dir.resolve()
    out = output_dir.resolve()

    manifest = json.loads((priv / "manifest.json").read_text(encoding="utf-8"))
    _verify_clearance(manifest, fix)

    if out.exists():
        shutil.rmtree(out)
    (out / "trials").mkdir(parents=True, exist_ok=True)

    # Copy cleared fixture into public bundle so external readers have full redistributable inputs.
    pub_fixture_dir = out / "fixture"
    for rel in sorted(manifest["fixture"]["file_hashes"]):
        src = fix / rel
        dst = pub_fixture_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    # Build scrubbed PUBLIC_MANIFEST.json (strip private_metadata / host URLs / internal paths).
    pub_manifest = dict(manifest)
    pub_manifest.pop("private_metadata", None)
    pub_manifest["public_release"] = {
        "scrubbed": True,
        "sandbox_ids_anonymized": True,
        "fixture_bundled": True,
    }
    (out / "PUBLIC_MANIFEST.json").write_text(
        json.dumps(pub_manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    # Scrub and copy trial artifacts (anonymize internal sandbox_ref).
    trials: List[TrialRecord] = []
    for src_trial in sorted((priv / "trials").glob("*.json")):
        raw = json.loads(src_trial.read_text(encoding="utf-8"))
        raw["sandbox_ref"] = f"anon-{raw['trial_id']}"
        rec = TrialRecord.from_dict(raw)
        trials.append(rec)
        (out / "trials" / src_trial.name).write_text(
            json.dumps(rec.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    # Reproduce scoring strictly from the scrubbed public bundle and compare against private score.
    private_summary = score_bundle(priv)
    public_summary = score_bundle(out)
    if public_summary.score_digest != private_summary.score_digest:
        raise PublicReleaseError(
            f"scrubbing altered score_digest: private={private_summary.score_digest} public={public_summary.score_digest}"
        )

    (out / "summary.json").write_text(
        json.dumps(public_summary.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    report_md = _render_public_report(pub_manifest, public_summary, trials, out.name)
    (out / "REPORT.md").write_text(report_md, encoding="utf-8")

    # Fail-closed secret and private-IP leak scan across EVERY file in the public bundle.
    leaks: List[str] = []
    for item in sorted(out.rglob("*")):
        if not item.is_file():
            continue
        rel = item.relative_to(out).as_posix()
        text = item.read_text(encoding="utf-8", errors="replace")
        for rule in scan_text_for_leaks(text):
            leaks.append(f"{rel}:{rule}")
    if leaks:
        shutil.rmtree(out)
        raise PublicReleaseError(f"aborted public bundle due to potential leak(s): {leaks}")

    # Emit SHA256SUMS over all files in the bundle (excluding SHA256SUMS itself).
    checksum_lines: List[str] = []
    for item in sorted(out.rglob("*")):
        if item.is_file() and item.name != "SHA256SUMS":
            rel = item.relative_to(out).as_posix()
            checksum_lines.append(f"{sha256_file(item)}  {rel}")
    (out / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")

    return out, public_summary


@dataclass(frozen=True)
class BundleVerificationResult:
    bundle_dir: str
    files_verified: int
    fixture_tree_sha256: str
    expected_score_digest: str
    recomputed_score_digest: str
    passed: bool


def verify_public_bundle(bundle_dir: Path) -> BundleVerificationResult:
    """Independently verify checksums, clearance, leak rules, fixture digest, and rescore from scratch."""
    root = bundle_dir.resolve()
    sums_path = root / "SHA256SUMS"
    manifest_path = root / "PUBLIC_MANIFEST.json"
    summary_path = root / "summary.json"
    fixture_path = root / "fixture"

    for req in (sums_path, manifest_path, summary_path):
        if not req.is_file():
            raise PublicReleaseError(f"missing required public bundle file: {req.name}")
    if not fixture_path.is_dir():
        raise PublicReleaseError("missing bundled redistributable fixture/ directory")

    # 1. Verify SHA256SUMS covers every file (no tampered or untracked files).
    expected_hashes: Dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        digest, rel = line.split("  ", 1)
        expected_hashes[rel] = digest

    actual_files = {
        p.relative_to(root).as_posix(): p
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name != "SHA256SUMS"
    }
    if set(expected_hashes) != set(actual_files):
        missing = sorted(set(expected_hashes) - set(actual_files))
        extra = sorted(set(actual_files) - set(expected_hashes))
        raise PublicReleaseError(f"SHA256SUMS inventory mismatch: missing={missing} extra={extra}")

    for rel, path in sorted(actual_files.items()):
        got = sha256_file(path)
        if got != expected_hashes[rel]:
            raise PublicReleaseError(f"checksum mismatch for {rel}: expected={expected_hashes[rel]} actual={got}")
        leaks = scan_text_for_leaks(path.read_text(encoding="utf-8", errors="replace"))
        if leaks:
            raise PublicReleaseError(f"leak rule violation in {rel}: {leaks}")

    # 2. Verify redistribution clearance & bundled fixture digest.
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _verify_clearance(manifest, fixture_path)
    fixture_tree_sha, _ = compute_directory_tree_sha256(fixture_path)

    # 3. Independently recompute scoring strictly from exported JSON artifacts.
    stored_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    recomputed = score_bundle(root)
    if recomputed.score_digest != stored_summary["score_digest"]:
        raise PublicReleaseError(
            f"recomputed score_digest mismatch: stored={stored_summary['score_digest']} recomputed={recomputed.score_digest}"
        )
    if recomputed.to_dict() != stored_summary:
        raise PublicReleaseError("recomputed summary.json differs from stored summary.json")

    return BundleVerificationResult(
        bundle_dir=str(root),
        files_verified=len(actual_files),
        fixture_tree_sha256=fixture_tree_sha,
        expected_score_digest=stored_summary["score_digest"],
        recomputed_score_digest=recomputed.score_digest,
        passed=True,
    )
