package slotlimiter

import (
	"sync"
	"testing"
)

func TestBasicAcquireAndTenantCap(t *testing.T) {
	l := NewSlotLimiter(4)
	id1, err := l.Acquire("alice", 2)
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	id2, err := l.Acquire("alice", 2)
	if err != nil {
		t.Fatalf("unexpected err: %v", err)
	}
	if _, err := l.Acquire("alice", 2); err != ErrTenantLimit {
		t.Fatalf("expected ErrTenantLimit, got %v", err)
	}
	l.Release(id1)
	l.Release(id2)
	if l.ActiveTotal() != 0 || l.ActiveTenant("alice") != 0 {
		t.Fatalf("expected zero active slots, got total=%d tenant=%d", l.ActiveTotal(), l.ActiveTenant("alice"))
	}
}

func TestConcurrentSafety(t *testing.T) {
	l := NewSlotLimiter(8)
	var wg sync.WaitGroup
	for i := 0; i < 32; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if id, err := l.Acquire("shared", 4); err == nil {
				l.Release(id)
			}
		}()
	}
	wg.Wait()
	if l.ActiveTotal() != 0 {
		t.Fatalf("leaked slots: %d", l.ActiveTotal())
	}
}
