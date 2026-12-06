# ADR-0003: Fixed-Window Per-Tenant Rate Limiting in Redis

- **Status:** Accepted
- **Date:** 2026-12-06

## Context
IndiaPII Shield exposes CPU-bound detection (`normalize -> regex/checksum -> NER`) and stateful vault/proxy endpoints. Without per-tenant rate limiting, a single noisy or abusive tenant can exhaust worker concurrency or Redis/LLM provider quotas.

## Options Considered
1. **Fixed-window counter (`INCR` + `EXPIRE` per `tenant_id:bucket`):**
   - **Pros:** Single atomic `INCR` round-trip per request (O(1) memory, ~0.2 ms in Redis), simple `Retry-After` calculation (`window_seconds - (now % window_seconds)`), zero Lua script maintenance.
   - **Cons:** **~2x boundary burst trade-off** — a tenant can send `N` requests at `t = 59s` and another `N` requests at `t = 61s`, achieving `2N` requests across a 2-second boundary.
2. **Sliding-window log / token bucket (Lua script + sorted sets):**
   - **Pros:** Smooths boundary bursts.
   - **Cons:** Higher Redis memory/CPU overhead per request and more complex atomic Lua scripts.

## Decision
Use **fixed-window per-tenant rate limiting** (`app/api/rate_limit.py`) returning HTTP `429` with `Retry-After`.

## Trade-offs & Consequences
- Accepted the ~2x boundary burst window in exchange for minimal Redis overhead and simple, auditable code.
- If strict burst smoothing is needed later, `RedisRateLimiter.check()` can be swapped to a Redis Lua token bucket without changing any API route.
