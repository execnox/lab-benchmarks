"use strict";

class IdempotentQueue {
  constructor(opts = {}) {
    this.maxAttempts = opts.maxAttempts ?? 3;
    this.baseDelayMs = opts.baseDelayMs ?? 10;
    this.maxDelayMs = opts.maxDelayMs ?? 100;
    this.ttlMs = opts.ttlMs ?? 60_000;
    this.now = opts.now ?? (() => Date.now());
    this.sleep = opts.sleep ?? ((ms) => new Promise((r) => setTimeout(r, ms)));
    this.cache = new Map();
  }

  // BUG: does not coalesce concurrent in-flight promises, retries 4xx, ignores maxDelayMs and TTL.
  async deliver(key, fn) {
    if (!key || typeof key !== "string") {
      throw new TypeError("idempotency key must be a non-empty string");
    }
    if (this.cache.has(key)) {
      return this.cache.get(key).value;
    }
    let lastErr;
    for (let attempt = 1; attempt <= this.maxAttempts; attempt++) {
      try {
        const value = await fn(attempt);
        this.cache.set(key, { value, completedAt: this.now() });
        return value;
      } catch (err) {
        lastErr = err;
        if (attempt < this.maxAttempts) {
          await this.sleep(this.baseDelayMs * attempt);
        }
      }
    }
    throw lastErr;
  }
}

module.exports = { IdempotentQueue };
