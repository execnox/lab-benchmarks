"""Hidden deterministic evaluation suite for v2/go_slot_limiter."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

HIDDEN_TEST = r"""package slotlimiter

import (
	"fmt"
	"sync"
	"sync/atomic"
	"testing"
)

func TestHiddenInvariants(t *testing.T) {
	// 1. Invalid quotas and empty tenant rejected without mutating state.
	bad := NewSlotLimiter(0)
	if _, err := bad.Acquire("alice", 1); err != ErrInvalidQuota {
		t.Fatalf("expected ErrInvalidQuota for globalMax=0, got %v", err)
	}
	l := NewSlotLimiter(6)
	if _, err := l.Acquire("", 2); err != ErrInvalidQuota {
		t.Fatalf("expected ErrInvalidQuota for empty tenant, got %v", err)
	}
	if _, err := l.Acquire("alice", 0); err != ErrInvalidQuota {
		t.Fatalf("expected ErrInvalidQuota for tenantMax=0, got %v", err)
	}
	if _, err := l.Acquire("alice", -3); err != ErrInvalidQuota {
		t.Fatalf("expected ErrInvalidQuota for negative tenantMax, got %v", err)
	}

	// 2. Double release and unknown lease release must never underflow.
	id1, err := l.Acquire("alice", 2)
	if err != nil {
		t.Fatalf("acquire failed: %v", err)
	}
	id2, err := l.Acquire("alice", 2)
	if err != nil {
		t.Fatalf("acquire 2 failed: %v", err)
	}
	l.Release(id1)
	l.Release(id1)
	l.Release("non-existent-lease")
	l.Release("")
	if l.ActiveTotal() != 1 || l.ActiveTenant("alice") != 1 {
		t.Fatalf("double release corrupted counts: total=%d tenant=%d", l.ActiveTotal(), l.ActiveTenant("alice"))
	}
	l.Release(id2)
	if l.ActiveTotal() != 0 || l.ActiveTenant("alice") != 0 {
		t.Fatalf("expected 0 after releasing all leases: total=%d tenant=%d", l.ActiveTotal(), l.ActiveTenant("alice"))
	}

	// 3. Tenant cap vs Global cap distinction.
	var held []string
	for i := 0; i < 6; i++ {
		id, err := l.Acquire(fmt.Sprintf("u%d", i), 2)
		if err != nil {
			t.Fatalf("fill global slot %d failed: %v", i, err)
		}
		held = append(held, id)
	}
	if _, err := l.Acquire("u99", 2); err != ErrGlobalLimit {
		t.Fatalf("expected ErrGlobalLimit when global full, got %v", err)
	}
	for _, id := range held {
		l.Release(id)
	}

	// 4. High-contention race + invariant stress test (64 goroutines x 50 iters).
	var maxObserved atomic.Int64
	var curObserved atomic.Int64
	var wg sync.WaitGroup
	for g := 0; g < 64; g++ {
		tenant := fmt.Sprintf("t-%d", g%8)
		wg.Add(1)
		go func() {
			defer wg.Done()
			for iter := 0; iter < 50; iter++ {
				id, err := l.Acquire(tenant, 2)
				if err == nil {
					now := curObserved.Add(1)
					for {
						prev := maxObserved.Load()
						if now <= prev || maxObserved.CompareAndSwap(prev, now) {
							break
						}
					}
					if l.ActiveTenant(tenant) > 2 {
						t.Errorf("tenant %s exceeded cap: %d", tenant, l.ActiveTenant(tenant))
					}
					curObserved.Add(-1)
					l.Release(id)
					l.Release(id) // intentional duplicate release under contention
				}
			}
		}()
	}
	wg.Wait()
	if maxObserved.Load() > 6 {
		t.Fatalf("global cap exceeded under contention: max=%d", maxObserved.Load())
	}
	if l.ActiveTotal() != 0 {
		t.Fatalf("leaked slots after stress: %d", l.ActiveTotal())
	}
}
"""


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    hidden_file = root / "eval_hidden_test.go"
    try:
        hidden_file.write_text(HIDDEN_TEST, encoding="utf-8")
        proc = subprocess.run(
            ["go", "test", "-race", "-count=1", "-v", "./..."],
            cwd=str(root),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            sys.stdout.write(proc.stdout)
            sys.stderr.write(proc.stderr)
            return proc.returncode
    finally:
        if hidden_file.exists():
            hidden_file.unlink()
    print("ALL_DETERMINISTIC_CHECKS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
