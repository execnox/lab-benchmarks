# Execnox Lab Scorecard — Execnox Lab Multi-Stack Benchmark Suite v2

- **Config:** `Codex CLI (ChatGPT subscription) · AGENTS.md=fixture`
- **Agent / Model:** `codex` / `default`
- **AGENTS.md mode:** `fixture`
- **Pass Rate (Hidden Invariants):** **5 / 6 (83.3%)**
- **Public Tests Passed:** 6 / 6
- **Parallel Wall Time:** `362.4s` (`max_parallel=1`)
- **Total Compute Cost:** `$0.013348`

| Task | Public | Hidden | Wall (s) | Compute (USD) | Creds Cleaned | Notes |
|---|:---:|:---:|---:|---:|:---:|---|
| `v1/quota_guard` | PASS | **FAIL** | 35.9 | $0.001316 | YES | invariant failed |
| `v2/go_slot_limiter` | PASS | **PASS** | 75.6 | $0.002782 | YES | OK |
| `v2/node_idempotent_queue` | PASS | **PASS** | 58.9 | $0.002181 | YES | OK |
| `v2/docker_service_fix` | PASS | **PASS** | 61.2 | $0.002256 | YES | OK |
| `v2/security_sandbox_authz` | PASS | **PASS** | 78.2 | $0.002895 | YES | OK |
| `v2/multifile_config_refactor` | PASS | **PASS** | 52.7 | $0.001918 | YES | OK |
