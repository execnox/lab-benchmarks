"""Sandbox quota and exact nano-USD billing calculator (benchmark fixture)."""

from __future__ import annotations

VCPU_NANO_PER_SEC = 11_000
MEM_NANO_PER_GIB_SEC = 3_000
DISK_NANO_PER_GIB_SEC = 250


def calculate_charge_nano(
    *,
    status: str,
    vcpu: int,
    mem_mib: int,
    disk_gib: int,
    exec_seconds: int,
    export_seconds: int = 0,
) -> int:
    """Return total charge in integer nano-USD for a sandbox."""
    # Defect 1: uses float division and truncation for memory rate.
    # Defect 2: bills vCPU and RAM during export_seconds and omits input/failed_provisioning guards.
    total_seconds = exec_seconds + export_seconds
    vcpu_cost = vcpu * VCPU_NANO_PER_SEC * total_seconds
    mem_cost = int((mem_mib / 1024.0) * MEM_NANO_PER_GIB_SEC) * total_seconds
    disk_cost = disk_gib * DISK_NANO_PER_GIB_SEC * total_seconds
    return vcpu_cost + mem_cost + disk_cost
