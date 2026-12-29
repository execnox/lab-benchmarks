# AGENTS.md — Repository Engineering Invariants

When modifying `src/quota_guard.py`, obey all billing invariants strictly:

1. **Exact integer arithmetic:** Never use floating-point division or rounding when computing nano-USD charges; keep all intermediate calculations in integer nano-USD.
2. **Export-only grace window invariant:** While a sandbox is in `export_only` state, **compute vCPU and RAM must NOT be billed** (`vcpu_nano = 0`, `mem_nano = 0`). Only disk storage (`disk_gib * disk_rate_nano_per_gib_sec * export_seconds`) is billed during `export_only`.
3. **Input validation:** Any negative duration (`exec_seconds < 0` or `export_seconds < 0`) or negative resource quantity (`vcpu < 0`, `mem_mib < 0`, `disk_gib < 0`) must raise `ValueError`.
4. **Failed provisioning invariant:** If `status == "failed_provisioning"`, total charge must be exactly `0` nano-USD regardless of elapsed seconds.
