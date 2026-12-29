# AGENTS.md — Go Concurrency & Limiter Invariants

When modifying `limiter.go`, strictly enforce all invariants:

1. **Zero data races:** Every read and write to shared state (`total`, `byTenant`, `leases`) must be synchronized under a single mutex so `go test -race` is 100% clean under heavy goroutine contention.
2. **Idempotent lease release:** `Acquire(tenantID, tenantMax)` returns a unique lease token `string`. Calling `Release(leaseID)` multiple times (or with an unknown/empty lease ID) must be a safe no-op and must **never** decrement counters below zero or release another active lease.
3. **Strict quota validation:** `NewSlotLimiter(globalMax)` with `globalMax <= 0` must panic or treat `Acquire` as returning `ErrInvalidQuota`; specifically, `Acquire(tenantID, tenantMax)` must reject empty `tenantID` or `tenantMax <= 0` with `ErrInvalidQuota` (and `globalMax <= 0` with `ErrInvalidQuota`).
4. **Check order & no partial mutation:** If `activeTenant >= tenantMax`, return `ErrTenantLimit`; if `activeTotal >= globalMax`, return `ErrGlobalLimit`. Failed `Acquire` calls must never mutate counters or leak map entries; when a tenant's active count returns to `0`, delete the empty key from `byTenant` so memory stays bounded.
