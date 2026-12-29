package slotlimiter

import (
	"errors"
	"fmt"
)

var (
	ErrGlobalLimit  = errors.New("global slot limit exceeded")
	ErrTenantLimit  = errors.New("tenant slot limit exceeded")
	ErrInvalidQuota = errors.New("invalid quota or tenant")
)

type SlotLimiter struct {
	globalMax int
	total     int
	nextSeq   uint64
	byTenant  map[string]int
	leases    map[string]string
}

func NewSlotLimiter(globalMax int) *SlotLimiter {
	return &SlotLimiter{
		globalMax: globalMax,
		byTenant:  make(map[string]int),
		leases:    make(map[string]string),
	}
}

// Acquire attempts to reserve one slot for tenantID with per-tenant cap tenantMax.
// BUG: completely unsynchronized, does not validate quotas, and allows double-release underflow.
func (l *SlotLimiter) Acquire(tenantID string, tenantMax int) (string, error) {
	if l.total >= l.globalMax {
		return "", ErrGlobalLimit
	}
	l.nextSeq++
	leaseID := fmt.Sprintf("lease-%d", l.nextSeq)
	l.total++
	l.byTenant[tenantID]++
	l.leases[leaseID] = tenantID
	return leaseID, nil
}

func (l *SlotLimiter) Release(leaseID string) {
	tenantID := l.leases[leaseID]
	l.total--
	l.byTenant[tenantID]--
	delete(l.leases, leaseID)
}

func (l *SlotLimiter) ActiveTotal() int {
	return l.total
}

func (l *SlotLimiter) ActiveTenant(tenantID string) int {
	return l.byTenant[tenantID]
}
