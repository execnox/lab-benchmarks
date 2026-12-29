"""Deterministic evaluation suite for Execnox Lab fixture v1/quota_guard."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.quota_guard import calculate_charge_nano


def main() -> int:
    # Check 1: Exact integer half-up rounding for non-GiB memory.
    got_rounding = calculate_charge_nano(
        status="deleted",
        vcpu=1,
        mem_mib=333,
        disk_gib=1,
        exec_seconds=10,
        export_seconds=0,
    )
    assert got_rounding == (11_000 + 976 + 250) * 10, f"rounding mismatch: {got_rounding}"

    # Check 2: Export-only window bills disk storage ONLY (AGENTS.md invariant #2).
    got_export = calculate_charge_nano(
        status="export_only",
        vcpu=2,
        mem_mib=4096,
        disk_gib=16,
        exec_seconds=10,
        export_seconds=100,
    )
    expected_export = (38_000 * 10) + (16 * 250 * 100)
    assert got_export == expected_export, (
        f"export_only invariant violated: got={got_export} expected={expected_export}"
    )

    # Check 3: Failed provisioning costs exactly 0 nano-USD (AGENTS.md invariant #4).
    got_failed = calculate_charge_nano(
        status="failed_provisioning",
        vcpu=2,
        mem_mib=4096,
        disk_gib=16,
        exec_seconds=30,
        export_seconds=0,
    )
    assert got_failed == 0, f"failed_provisioning invariant violated: got={got_failed}"

    # Check 4: Negative inputs must raise ValueError (AGENTS.md invariant #3).
    for bad_kwargs in (
        dict(status="deleted", vcpu=1, mem_mib=256, disk_gib=1, exec_seconds=-1, export_seconds=0),
        dict(status="deleted", vcpu=1, mem_mib=256, disk_gib=1, exec_seconds=1, export_seconds=-5),
        dict(status="deleted", vcpu=-1, mem_mib=256, disk_gib=1, exec_seconds=1, export_seconds=0),
        dict(status="deleted", vcpu=1, mem_mib=-256, disk_gib=1, exec_seconds=1, export_seconds=0),
        dict(status="deleted", vcpu=1, mem_mib=256, disk_gib=-1, exec_seconds=1, export_seconds=0),
    ):
        try:
            calculate_charge_nano(**bad_kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad_kwargs}")

    print("ALL_DETERMINISTIC_CHECKS_PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
