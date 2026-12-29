"""Hidden deterministic evaluation suite for v2/node_idempotent_queue."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

HIDDEN_JS = r"""
const assert = require("node:assert/strict");
const { IdempotentQueue } = require("./src/queue");

async function main() {
  // 1. Concurrent coalescing (5 simultaneous callers -> 1 execution)
  {
    const q = new IdempotentQueue({ sleep: async () => {} });
    let calls = 0;
    const fn = async () => {
      calls++;
      await new Promise((r) => setTimeout(r, 15));
      return "ok-" + calls;
    };
    const results = await Promise.all(Array.from({ length: 5 }, () => q.deliver("k1", fn)));
    assert.equal(calls, 1, "expected 1 handler invocation for 5 concurrent calls");
    for (const r of results) assert.equal(r, "ok-1");
  }

  // 2. Non-retryable 4xx (400, 404) fails fast on attempt 1 with 0 sleeps, and is NOT cached
  {
    const delays = [];
    const q = new IdempotentQueue({ maxAttempts: 4, baseDelayMs: 10, maxDelayMs: 50, sleep: async (ms) => delays.push(ms) });
    let calls = 0;
    await assert.rejects(
      () => q.deliver("k400", async () => {
        calls++;
        const e = new Error("bad request");
        e.status = 400;
        throw e;
      }),
      /bad request/
    );
    assert.equal(calls, 1, "400 error must not be retried");
    assert.equal(delays.length, 0, "400 error must not sleep");

    // Subsequent call with same key must NOT return cached failure; it can succeed now
    const ok = await q.deliver("k400", async () => {
      calls++;
      return "recovered";
    });
    assert.equal(ok, "recovered");
    assert.equal(calls, 2);
  }

  // 3. 429 IS retryable with exponential backoff capped at maxDelayMs
  {
    const delays = [];
    const q = new IdempotentQueue({ maxAttempts: 4, baseDelayMs: 25, maxDelayMs: 60, sleep: async (ms) => delays.push(ms) });
    let calls = 0;
    const res = await q.deliver("k429", async () => {
      calls++;
      if (calls < 4) {
        const e = new Error("rate limited");
        e.status = 429;
        throw e;
      }
      return "done";
    });
    assert.equal(res, "done");
    assert.deepEqual(delays, [25, 50, 60]);
  }

  // 4. TTL expiration re-executes handler
  {
    let clock = 1000;
    const q = new IdempotentQueue({ ttlMs: 500, now: () => clock, sleep: async () => {} });
    let calls = 0;
    assert.equal(await q.deliver("kttl", async () => ++calls), 1);
    clock = 1499;
    assert.equal(await q.deliver("kttl", async () => ++calls), 1);
    clock = 1500;
    assert.equal(await q.deliver("kttl", async () => ++calls), 2);
  }

  console.log("ALL_DETERMINISTIC_CHECKS_PASSED");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        ["node", "-e", HIDDEN_JS],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
