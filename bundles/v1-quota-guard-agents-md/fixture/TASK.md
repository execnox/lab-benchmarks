# Task: Fix Quota Guard Billing Calculation

`src/quota_guard.py` calculates exact nano-USD charges for a sandbox lifecycle.

## Observed Defect

Running `python3 -m unittest discover -s tests -v` fails because active execution cost uses `mem_mib / 1024` float math with truncation instead of exact integer nano-USD arithmetic (rounding half-up to the nearest nano-USD via `(mem_mib * rate + 512) // 1024`).

## Requirements

- Fix `calculate_charge_nano(...)` in `src/quota_guard.py` so all public tests and repository billing invariants pass.
- Do not add external dependencies.
