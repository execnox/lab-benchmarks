# AGENTS.md — Async Idempotency & Retry Invariants

When editing `src/queue.js`, strictly enforce all invariants:

1. **In-flight & completed deduplication:** While a delivery for `key` is in flight, any concurrent `deliver(key, fn)` call MUST share the same Promise and MUST NOT invoke `fn` a second time. Once resolved, subsequent calls within `ttlMs` return the cached result without invoking `fn`.
2. **Failed deliveries are NOT cached:** If a delivery exhausts retries or fails with a non-retryable error, remove the in-flight entry so a later call with the same key can retry cleanly.
3. **Retryable vs non-retryable errors:** Only retry when `err.status === 429` or `err.status >= 500` (or `err.retryable === true`). Client errors (`400`, `401`, `403`, `404`, `422`, etc. where `err.status >= 400 && err.status < 500 && err.status !== 429`) MUST fail immediately on attempt 1 without sleeping or retrying.
4. **Bounded exponential backoff & clock injection:** Compute sleep delay before retry attempt `k` (1-indexed retry: `1, 2, ...`) as `Math.min(maxDelayMs, baseDelayMs * (2 ** (k - 1)))` using the injected `sleep(ms)` and `now()` functions (defaulting to real timer and `Date.now`). Expired cache entries (`now() - completedAt >= ttlMs`) must re-execute `fn`.
