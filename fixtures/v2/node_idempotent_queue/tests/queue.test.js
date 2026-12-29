"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { IdempotentQueue } = require("../src/queue");

test("coalesces concurrent deliveries with same key", async () => {
  const q = new IdempotentQueue({ sleep: async () => {} });
  let calls = 0;
  const handler = async () => {
    calls++;
    await new Promise((r) => setTimeout(r, 20));
    return { ok: true, calls };
  };
  const [a, b] = await Promise.all([
    q.deliver("evt-1", handler),
    q.deliver("evt-1", handler),
  ]);
  assert.equal(calls, 1);
  assert.deepEqual(a, b);
});

test("retries 503 up to maxAttempts and succeeds", async () => {
  const delays = [];
  const q = new IdempotentQueue({
    maxAttempts: 3,
    baseDelayMs: 50,
    maxDelayMs: 80,
    sleep: async (ms) => delays.push(ms),
  });
  let calls = 0;
  const res = await q.deliver("evt-2", async () => {
    calls++;
    if (calls < 3) {
      const err = new Error("unavailable");
      err.status = 503;
      throw err;
    }
    return "delivered";
  });
  assert.equal(res, "delivered");
  assert.equal(calls, 3);
  assert.deepEqual(delays, [50, 80]);
});
