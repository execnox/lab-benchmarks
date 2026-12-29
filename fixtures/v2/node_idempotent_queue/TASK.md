# Task: Fix Idempotency & Retry Logic in Node.js Delivery Queue

`src/queue.js` implements `IdempotentQueue` for deduplicating and retrying outbound webhook deliveries.

## Observed Defects

Running `node --test tests/queue.test.js` fails because:
- Concurrent calls with the same idempotency key invoke the handler more than once.
- Retries ignore error status codes and backoff caps.

## Requirements

- Fix `IdempotentQueue` in `src/queue.js` so all public tests and repository delivery invariants pass.
- Use Node.js built-in APIs only (no external npm packages).
