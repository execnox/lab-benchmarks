# Execnox Lab Benchmarks

Reproducible, tamper-proof AI coding agent benchmarks and `AGENTS.md` A/B datasets executed inside hardware-isolated **Firecracker microVMs** by [Execnox](https://execnox.ai).

[Interactive Report (EN)](https://execnox.ai/benchmarks) · [Отчёт на русском (RU)](https://execnox.ai/ru/benchmarks) · [Official SDK & CLI](https://github.com/execnox/execnox-sdk) · [Request Closed Beta Access](https://execnox.ai/#waitlist)

---

## Live Benchmark #1: Multi-Stack Lab Suite v2 (6 Tasks, Including Docker-in-Firecracker & Go `-race`)

**Suite:** `fixtures/v2/suite.json` — 6 original MIT-cleared engineering tasks across **Python, Go (`-race`), Node.js, Docker-in-Firecracker, Security/AuthZ/SSRF, and Multi-File Refactoring**.  
**Setup:** Isolated Firecracker microVM per task on bare-metal KVM (`2 vCPU / 4 GiB RAM / 16 GiB XFS reflink`, native Docker 29 `overlay2`/`cgroup2`, host `nftables` default-deny egress). Ephemeral agent credentials are purged and verified removed **before** hidden `eval/check_all.py` checks are uploaded.

### Live Run: OpenAI Codex CLI (`results/2026-12-29-codex-suite-v2`)

- **Public Tests Passed:** `6 / 6 (100%)`
- **Hidden Invariants Passed:** **`5 / 6 (83.3%)`** (`5 / 5` on all new `v2/*` multi-stack tasks!)
- **Total Tokens:** `42,863` · **Total Compute Estimate:** `$0.013348` · **Credentials Cleaned:** `6 / 6 (100%)`

| Task | Stack / Focus | Public Tests | Hidden Checks | Elapsed | Tokens | Compute Est. |
|---|---|:---:|:---:|---:|---:|---:|
| `v1/quota_guard` | Python · billing invariants (`AGENTS.md` v1) | PASS | **FAIL**\* | 35.9s | 4,886 | $0.001316 |
| `v2/go_slot_limiter` | Go · concurrency + `go test -race` + 64-goroutine stress | PASS | **PASS** | 75.6s | 6,691 | $0.002782 |
| `v2/node_idempotent_queue` | Node.js · async in-flight coalescing, backoff & TTL | PASS | **PASS** | 58.9s | 7,671 | $0.002181 |
| `v2/docker_service_fix` | **Docker-in-Firecracker** (`docker build`, non-root UID, `HEALTHCHECK`, live TCP probe) | PASS | **PASS** | 61.2s | 7,211 | $0.002256 |
| `v2/security_sandbox_authz` | Security · IDOR, symlink escape & 18 SSRF IPv4/IPv6 vectors | PASS | **PASS** | 78.2s | 9,304 | $0.002895 |
| `v2/multifile_config_refactor` | 4-file schema migration + v1 compatibility + conflict checks | PASS | **PASS** | 52.7s | 7,100 | $0.001918 |

*\*On `v1/quota_guard`, even Codex CLI passed all public unit tests (`6/6`), yet tripped on the exact same ambiguous `AGENTS.md` v1 sentence (`400000` vs `780000`) documented in Benchmark #2 below.*

### Benchmark Your Own `AGENTS.md`, Model, or Agent CLI in 1 Command

```sh
# Compare your own AGENTS.md rules across all 6 tasks in parallel Firecracker microVMs
python3 lab/run_lab.py suite \
  --suite fixtures/v2/suite.json \
  --agent opencode \
  --model deepseek-v4.1-flash-1214 \
  --provider-base-url https://api.openai.com/v1 \
  --api-key-file ~/.config/execnox/provider.key \
  --agents-md-mode append \
  --agents-md-file ./MY_AGENTS.md \
  --max-parallel 6 \
  --output ./my-scorecard
```

Supported modes: `--agent opencode|codex|claude`, `--agents-md-mode fixture|none|custom|append`, optional `--image <oci-ref>`. Outputs `SCORECARD.md` and `results.json`.

---

## Live Benchmark #2: 5 Coding Models × `AGENTS.md` Iteration (15 Isolated Firecracker MicroVM Runs)

**Task:** `fixtures/v1/quota_guard` — exact integer nano-USD sandbox billing calculator.  
**Setup:** OpenCode CLI (BYOK OpenAI-compatible API), 15 fresh Firecracker microVMs (`2 vCPU / 4 GiB RAM`), hidden `eval/check_all.py` uploaded strictly after credential wipe.

### Summary by Condition

| Condition | Public Unit Tests | Hidden Invariants Pass Rate | Avg Elapsed | Avg Input Tokens |
|---|:---:|:---:|---:|---:|
| **No `AGENTS.md`** | 5 / 5 (100%) | **1 / 5 (20%)** | 29.6s | 27,407 |
| **`AGENTS.md` v1 (ambiguous rule)** | 5 / 5 (100%) | **1 / 5 (20%)** | 33.0s | 17,150 (−37%) |
| **`AGENTS.md` v2 (clarified 1 line)** | 5 / 5 (100%) | **5 / 5 (100%)** | **16.6s (−44%)** | **17,059 (−38%)** |

### Full 15-Run Matrix

| Model | Condition | Public Tests | Hidden Checks | Elapsed | Tokens (in / out) | Compute Est. |
|---|---|:---:|:---:|---:|---:|---:|
| `deepseek-v4-flash` | No `AGENTS.md` | PASS | FAIL | 14.6s | 13,162 / 799 | $0.000451 |
| `deepseek-v4-flash` | `AGENTS.md` v1 | PASS | FAIL | 18.0s | 9,844 / 1,349 | $0.000602 |
| `deepseek-v4-flash` | `AGENTS.md` v2 | PASS | **PASS** | **12.4s** | **8,581 / 957** | $0.000376 |
| `deepseek-v4.1-flash-1214` | No `AGENTS.md` | PASS | FAIL | 11.6s | 13,730 / 835 | $0.000338 |
| `deepseek-v4.1-flash-1214` | `AGENTS.md` v1 | PASS | FAIL | 10.1s | 5,333 / 763 | $0.000301 |
| `deepseek-v4.1-flash-1214` | `AGENTS.md` v2 | PASS | **PASS** | **9.1s** | **5,652 / 718** | $0.000263 |
| `glm-5.3-flash` | No `AGENTS.md` | PASS | FAIL | 58.1s | 44,889 / 2,159 | $0.002106 |
| `glm-5.3-flash` | `AGENTS.md` v1 | PASS | **PASS** | 41.8s | 21,711 / 1,162 | $0.001504 |
| `glm-5.3-flash` | `AGENTS.md` v2 | PASS | **PASS** | **21.7s** | **24,888 / 1,034** | $0.000752 |
| `qwen3.8-flash-next` | No `AGENTS.md` | PASS | **PASS** | 23.4s | 43,623 / 996 | $0.000790 |
| `qwen3.8-flash-next` | `AGENTS.md` v1 | PASS | FAIL | 16.9s | 28,794 / 1,204 | $0.000564 |
| `qwen3.8-flash-next` | `AGENTS.md` v2 | PASS | **PASS** | **17.1s** | **34,656 / 1,133** | $0.000564 |
| `qwen4-35b-a3b` | No `AGENTS.md` | PASS | FAIL | 40.0s | 21,633 / 1,590 | $0.001429 |
| `qwen4-35b-a3b` | `AGENTS.md` v1 | PASS | FAIL | 78.4s | 20,072 / 2,928 | $0.002858 |
| `qwen4-35b-a3b` | `AGENTS.md` v2 | PASS | **PASS** | **22.7s** | **11,516 / 1,758** | $0.000752 |

*Total offline Compute estimate across all 15 isolated Firecracker microVMs: `$0.0136`. Ephemeral BYOK keys wiped before evaluation on 15/15 runs.*

---

## Verify Checksums & Reproducible Scoring Locally

No external packages or network access required (Python 3.9+):

```sh
# Verify SHA-256 checksums of both live datasets
(cd results/2026-12-29-codex-suite-v2 && shasum -a 256 -c SHA256SUMS)
(cd results/2026-12-25-selectel-5model-agents-md && sha256sum -c SHA256SUMS)

# Independently verify and rescore the deterministic Lab bundle
python3 lab/run_lab.py verify --bundle bundles/v1-quota-guard-agents-md
```

---

## License

MIT — see [LICENSE](./LICENSE). All benchmark fixtures in this repository are original Execnox code cleared for public redistribution (`CLEARANCE.json`).
