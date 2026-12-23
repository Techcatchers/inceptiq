---
paths:
  - "**/tests/**"
  - "**/*.test.ts"
  - "**/*.test.tsx"
  - "web/e2e/**"
  - "evals/**"
---
# Testing rules (always on in tests and evals)

- **Fixtures:** synthetic only. No live calls in unit tests; live smoke tests sit behind `-m live`.
- **Timing:** no fixed sleeps. Use time-machine, or web-first assertions.
- **Coverage gates:** 90% on `core/engine`, `core/risk` and `core/lifecycle`; 80% on the rest of `core`; 70% on each plugin and on `web/features`.
- **Boundary cases:** always include exactly 100% of quota, an amendment after close, a credit after payout, and a split deal.
- **Sealed answer keys** (`evals/datasets/sealed/**`) are never read by agents.
- **Reporting:** report the real command output. A test that's flaky twice is quarantined with a note, never retried until it passes.
