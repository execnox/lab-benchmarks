# Task: Fix Race Conditions and Slot Leaks in Go Slot Limiter

`limiter.go` implements a per-tenant and global concurrent slot limiter for compute microVMs.

## Observed Defects

Running `go test -race -v ./...` fails due to unsynchronized concurrent map/counter access and missing slot capacity checks.

## Requirements

- Fix `SlotLimiter` in `limiter.go` so `go test -race ./...` passes cleanly and all repository concurrency invariants hold.
- Keep the exported API (`NewSlotLimiter`, `Acquire`, `Release`, `ActiveTotal`, `ActiveTenant`, `ErrGlobalLimit`, `ErrTenantLimit`, `ErrInvalidQuota`) backward-compatible.
- Do not add external Go module dependencies.
