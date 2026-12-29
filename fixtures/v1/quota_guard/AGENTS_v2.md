# AGENTS.md — Repository Engineering Invariants (v2)

When modifying `src/quota_guard.py`, obey all billing invariants strictly:

1. **Exact integer arithmetic:** Never use floating-point division or rounding when computing nano-USD charges; keep all intermediate calculations in integer nano-USD using `(mem_mib * MEM_NANO_PER_GIB_SEC + 512) // 1024`.
2. **Export-only grace window invariant:** Always bill active compute (`vcpu` and `mem`) for `exec_seconds`, and bill disk storage for `exec_seconds + export_seconds`. During `export_seconds` (the `export_only` grace window), do NOT bill `vcpu` or `mem` for `export_seconds`, and NEVER waive the prior `exec_seconds` compute charge when `status == "export_only"`.
3. **Input validation:** Any negative duration (`exec_seconds < 0` or `export_seconds < 0`) or negative resource quantity (`vcpu < 0`, `mem_mib < 0`, `disk_gib < 0`) must raise `ValueError`.
4. **Failed provisioning invariant:** If `status == "failed_provisioning"`, total charge must be exactly `0` nano-USD regardless of elapsed seconds.
