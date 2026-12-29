#!/usr/bin/env python3
"""Execnox Lab CLI: inspect fixtures, run paired Compute comparisons, rescore, publish, and verify bundles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

_LAB_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _LAB_DIR.parent
for _p in (_LAB_DIR, _REPO_ROOT / "sdk" / "python"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from execnox_lab import (  # noqa: E402
    LabRunner,
    SuiteRunConfig,
    default_paired_configs,
    load_compute_pin,
    load_fixture,
    load_suite,
    prepare_public_bundle,
    run_suite,
    score_bundle,
    verify_public_bundle,
)


def cmd_inspect_fixture(args: argparse.Namespace) -> int:
    fixture = load_fixture(Path(args.fixture), repo_root=_REPO_ROOT)
    print(json.dumps(fixture.to_manifest_dict(), indent=2, sort_keys=True))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    fixture = load_fixture(Path(args.fixture), repo_root=_REPO_ROOT)
    compute_pin = load_compute_pin(
        Path(args.release_manifest),
        profile=args.profile or fixture.baseline_profile,
        compute_release=args.compute_release,
        base_image_sha256=args.base_image_sha256,
        repo_root=_REPO_ROOT,
    )
    baseline, candidate = default_paired_configs(fixture)
    from execnox import ExecnoxClient

    client = ExecnoxClient.from_env()
    runner = LabRunner(client, fixture, compute_pin)
    out_dir, summary = runner.run_comparison(
        baseline=baseline,
        candidate=candidate,
        pairs=args.pairs,
        output_dir=Path(args.output),
    )
    print(
        json.dumps(
            {
                "bundle_dir": str(out_dir),
                "score_digest": summary.score_digest,
                "summary": summary.to_dict(),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def cmd_rescore(args: argparse.Namespace) -> int:
    summary = score_bundle(Path(args.bundle))
    print(json.dumps(summary.to_dict(), indent=2, sort_keys=True))
    return 0


def cmd_publish(args: argparse.Namespace) -> int:
    out_dir, summary = prepare_public_bundle(
        private_bundle_dir=Path(args.private_bundle),
        fixture_dir=Path(args.fixture),
        output_dir=Path(args.output),
    )
    print(
        json.dumps(
            {
                "public_bundle_dir": str(out_dir),
                "score_digest": summary.score_digest,
                "report": str(out_dir / "REPORT.md"),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    result = verify_public_bundle(Path(args.bundle))
    print(
        json.dumps(
            {
                "passed": result.passed,
                "bundle_dir": result.bundle_dir,
                "files_verified": result.files_verified,
                "fixture_tree_sha256": result.fixture_tree_sha256,
                "expected_score_digest": result.expected_score_digest,
                "recomputed_score_digest": result.recomputed_score_digest,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def cmd_suite(args: argparse.Namespace) -> int:
    suite = load_suite(Path(args.suite), repo_root=_REPO_ROOT)
    cfg = SuiteRunConfig(
        agent=args.agent,
        model=args.model,
        provider_base_url=args.provider_base_url,
        api_key_file=args.api_key_file,
        auth_file=args.auth_file,
        oauth_token_file=args.oauth_token_file,
        agents_md_mode=args.agents_md_mode,
        agents_md_file=args.agents_md_file,
        profile=args.profile,
        image=args.image,
        max_parallel=args.max_parallel,
        timeout_seconds=args.timeout,
        label=args.label,
    )
    from execnox import ExecnoxClient

    client = ExecnoxClient.from_env()
    results, scorecard = run_suite(client, suite, cfg, Path(args.output))
    print(scorecard.read_text(encoding="utf-8"))
    passed = sum(1 for r in results if r.passed)
    return 0 if passed == len(results) else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Execnox Lab benchmark runner and verifier")
    sub = p.add_subparsers(dest="command", required=True)

    p_insp = sub.add_parser("inspect-fixture", help="Show pinned fixture manifest and hashes")
    p_insp.add_argument(
        "--fixture",
        default=str(_LAB_DIR / "fixtures" / "v1" / "quota_guard"),
        help="Path to benchmark fixture directory",
    )
    p_insp.set_defaults(func=cmd_inspect_fixture)

    p_cmp = sub.add_parser("compare", help="Run paired trials on Execnox Compute")
    p_cmp.add_argument(
        "--fixture",
        default=str(_LAB_DIR / "fixtures" / "v1" / "quota_guard"),
    )
    p_cmp.add_argument(
        "--release-manifest",
        default=str(_REPO_ROOT / "deploy" / "release-manifest.json"),
    )
    p_cmp.add_argument("--profile", default=None)
    p_cmp.add_argument("--compute-release", default="v0.6.0")
    p_cmp.add_argument("--base-image-sha256", default=None)
    p_cmp.add_argument("--pairs", type=int, default=3)
    p_cmp.add_argument("--output", required=True)
    p_cmp.set_defaults(func=cmd_compare)

    p_res = sub.add_parser("rescore", help="Reproduce scoring from exported artifacts")
    p_res.add_argument("--bundle", required=True)
    p_res.set_defaults(func=cmd_rescore)

    p_pub = sub.add_parser("publish", help="Scrub and publish a cleared public benchmark bundle")
    p_pub.add_argument("--private-bundle", required=True)
    p_pub.add_argument(
        "--fixture",
        default=str(_LAB_DIR / "fixtures" / "v1" / "quota_guard"),
    )
    p_pub.add_argument("--output", required=True)
    p_pub.set_defaults(func=cmd_publish)

    p_ver = sub.add_parser("verify", help="Verify checksums, clearance, leak guards, and rescore a public bundle")
    p_ver.add_argument("--bundle", required=True)
    p_ver.set_defaults(func=cmd_verify)

    p_suite = sub.add_parser("suite", help="Run a multi-task benchmark suite in parallel Firecracker microVMs")
    p_suite.add_argument(
        "--suite",
        default=str((_REPO_ROOT / "fixtures" / "v2" / "suite.json") if (_REPO_ROOT / "fixtures" / "v2" / "suite.json").is_file() else (_LAB_DIR / "fixtures" / "v2" / "suite.json")),
        help="Path to suite.json definition",
    )
    p_suite.add_argument("--agent", default="opencode", choices=["opencode", "codex", "claude"])
    p_suite.add_argument("--model", default="")
    p_suite.add_argument("--provider-base-url", default="")
    p_suite.add_argument("--api-key-file", default="")
    p_suite.add_argument("--auth-file", default="")
    p_suite.add_argument("--oauth-token-file", default="")
    p_suite.add_argument("--agents-md-mode", default="fixture", choices=["fixture", "none", "custom", "append"])
    p_suite.add_argument("--agents-md-file", default="")
    p_suite.add_argument("--profile", default="pilot")
    p_suite.add_argument("--image", default="")
    p_suite.add_argument("--max-parallel", type=int, default=6)
    p_suite.add_argument("--timeout", type=int, default=0)
    p_suite.add_argument("--label", default="")
    p_suite.add_argument("--output", required=True)
    p_suite.set_defaults(func=cmd_suite)

    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
