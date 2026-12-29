# Execnox Lab Benchmark Report — v1/quota_guard (v1.0.0)

**Bundle:** `v1-quota-guard-agents-md`  
**Scoring Version:** `v1`  
**Canonical Score Digest (SHA-256):** `4242bf709076b2dd79e81765c0dcf98d46ce9503b7f3f0481a176d76da77d098`  
**Fixture License & Clearance:** `MIT` (`redistributable=true`, copyright `Execnox`)

## 1. Executive Summary

This report compares two configurations on the versioned Execnox Lab benchmark fixture `v1/quota_guard` across **3 paired trials** (6 isolated Execnox Compute microVM runs, alternating `(baseline, candidate)` and `(candidate, baseline)` order).

- **Single Varied Dimension:** `agents_md`
- **Baseline (`baseline-no-agents-md`):** 0/3 passed (`0.0%`), median elapsed `3.227s`
- **Candidate (`candidate-with-agents-md`):** 3/3 passed (`100.0%`), median elapsed `3.241s`
- **Success Rate Delta (candidate - baseline):** `+100.0 percentage points`
- **Paired Outcomes:** candidate-only pass=`3`, baseline-only pass=`0`, both pass=`0`, both fail=`0`

> **Scope Note:** Both arms in this benchmark use `model_id="execnox-deterministic-harness/v1"`. Results validate the end-to-end Execnox Compute + Lab benchmark harness and the isolated impact of `AGENTS.md` context rather than comparing live third-party LLM model capabilities.

## 2. Comparison Table

| Metric | Baseline (`baseline-no-agents-md`) | Candidate (`candidate-with-agents-md`) |
| --- | --- | --- |
| Trials | `3` | `3` |
| Success Rate | `0/3` (`0.0%`) | `3/3` (`100.0%`) |
| Failure Categories | `{"budget_exceeded": 0, "check_failed": 3, "harness_error": 0, "pass": 0, "sandbox_error": 0, "timeout": 0}` | `{"budget_exceeded": 0, "check_failed": 0, "harness_error": 0, "pass": 3, "sandbox_error": 0, "timeout": 0}` |
| Elapsed Min / Median / Mean / Max (s) | `3.188` / `3.227` / `3.226` / `3.262` | `3.225` / `3.241` / `3.288` / `3.396` |
| Elapsed Stdev (s) | `0.037` | `0.094` |
| Compute Cost Total (reconciled ledger) | $0.000114 | $0.000114 |
| Compute Cost Mean / Trial | $0.000038 | $0.000038 |
| Inference Cost Total | missing (3/3 trials) | missing (3/3 trials) |
| Total Cost (Compute + Inference) | missing (3/3 trials) | missing (3/3 trials) |

## 3. Pinned Environment & Configuration Manifest

### Compute Runtime Pin
- **Compute Release:** `v0.6.0` (profile `pilot`: `2 vCPU`, `4096 MiB RAM`, `16 GiB disk`)
- **Platform Commit:** `08ab2a21d0a82ecee566e5411f7ac494c9f7825871ed2977a239c1aa46855507`
- **Firecracker:** `v1.18.0` (`sha256: b33f46cd6d88834cf6a4f8d184f08f219809c636236bffd286d233a60602a2ba`)
- **Kernel (`vmlinux`):** `6.18.62+` (`build_id: 20261202-5d68cf7f7993-0`, `sha256: 2e818477d7d6a7af007af7c3617c18da3ba23d146cfe08aee1c2ee604ec02aa7`)
- **Base Image:** `ubuntu-24.04` (`build_id: 20261202-5d68cf7f7993-0`, `sha256: c8cbc74438801a1e8b146e2885b66cbcf5c8c4848151c43745e02c90702b8398`)

### Fixture Pin
- **Fixture ID / Version:** `v1/quota_guard` / `1.0.0`
- **Input Revision:** `08ab2a21d0a82ecee566e5411f7ac494c9f7825871ed2977a239c1aa46855507`
- **Fixture Tree SHA-256:** `504a42e6a61122d156d0ab51fa622629c95a04c0014f5ed448995660ac6f3099`
- **Timeout:** `120s`

### Configuration Arms
- **Baseline (`baseline-no-agents-md`, `sha256: e357c151471cb00efb3e28fd88c3cde1d41ecbfe4d8ad08821983eea17533651`):** `agent=execnox-lab-harness@1.0.0`, `model_id=execnox-deterministic-harness/v1`, `sampling={"max_tokens": 2048, "seed": 42, "temperature": 0.0, "top_p": null}`, `agents_md={"enabled": false, "path": null, "sha256": null}`, `skills=[]`, `mcp_servers=[]`
- **Candidate (`candidate-with-agents-md`, `sha256: 68d4c129b452fe669be36c256a6fb2f28e8614d2367bf6e6270aa1c8a11e997e`):** `agent=execnox-lab-harness@1.0.0`, `model_id=execnox-deterministic-harness/v1`, `sampling={"max_tokens": 2048, "seed": 42, "temperature": 0.0, "top_p": null}`, `agents_md={"enabled": true, "path": "AGENTS.md", "sha256": "ea2e63f42ec356f0d853d171c9debb1efefca19401b7b0f05237193b14e26453"}`, `skills=[]`, `mcp_servers=[]`

## 4. Per-Trial Breakdown

| Pair | Order | Config | Outcome | Elapsed (s) | Compute Cost (USD) | Inference Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | `baseline-no-agents-md` | `check_failed` | `3.262` | $0.000038 | missing |
| 1 | 2 | `candidate-with-agents-md` | `pass` | `3.396` | $0.000038 | missing |
| 2 | 1 | `candidate-with-agents-md` | `pass` | `3.241` | $0.000038 | missing |
| 2 | 2 | `baseline-no-agents-md` | `check_failed` | `3.188` | $0.000038 | missing |
| 3 | 1 | `baseline-no-agents-md` | `check_failed` | `3.227` | $0.000038 | missing |
| 3 | 2 | `candidate-with-agents-md` | `pass` | `3.225` | $0.000038 | missing |

## 5. Scoring Rules & Missing-Cost Policy

- **Success Rule:** A trial passes if and only if sandbox provisioning succeeds, the agent step completes without harness/sandbox/budget errors, elapsed_seconds <= timeout_seconds, no command times out, and every pinned deterministic check exits with code 0.
- **Timeout Rule:** Any trial whose agent command or deterministic check exceeds timeout_seconds or reports timed_out=true is classified as failure_category='timeout' (passed=false). Elapsed time and incurred Compute cost are retained in the trial record.
- **Missing-Cost Rule:** Compute cost (from /v1/sandboxes/{id}/usage) and inference cost (from model provider billing, if applicable) are tracked separately. Missing costs are represented explicitly as null (never coerced to 0.0). If any trial has inference_cost_usd=null, aggregate inference_cost_usd and total_cost_usd report null alongside missing_inference_cost_trials.

## 6. Sources of Variation

- Firecracker microVM boot and rootfs copy-on-write timing jitter on the KVM host.
- Host CPU scheduling and page-cache warmth across sequential sandbox lifecycles.
- Wall-clock HTTP/SSH-tunnel round-trip latency during file upload and command polling.
- When replacing the deterministic baseline harness with a live LLM model, stochastic token sampling and upstream provider latency add further variance.

## 7. Reproduce Scoring From This Published Bundle

In any clean Python 3.9+ environment (zero external packages, zero network access):

```sh
python3 lab/run_lab.py verify --bundle lab/bundles/public/v1-quota-guard-agents-md
```

Or run the self-contained checksum + rescoring verification directly inside the bundle directory:

```sh
sha256sum -c SHA256SUMS
```

Expected `score_digest`: `4242bf709076b2dd79e81765c0dcf98d46ce9503b7f3f0481a176d76da77d098`.
