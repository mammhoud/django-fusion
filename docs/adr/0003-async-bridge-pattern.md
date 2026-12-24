# ADR-0003: Async Bridge Pattern for Rust ↔ Python ASGI Integration

**Status:** Accepted
**Date:** 2026-12-23
**Deciders:** django-fusion team
**Tags:** rust, python, async, asgi, pyo3

## Context

The Rust ASGI server (`rust-server/`) needs to call the Python ASGI application (`PythonAsgiBridge.handle()`) for each incoming HTTP request. The bridge must:

1. Not block the Tokio event loop while waiting for Python to process the request
2. Support true async Python handlers (streaming responses, WebSocket)
3. Manage the GIL correctly — Python code must run with the GIL held
4. Maintain backward compatibility with sync callers (tests, legacy code)
5. Be performant under high concurrency

## Decision

We will use **`pyo3_async_runtimes::tokio::future_into_py`** to run Python async coroutines directly on the Tokio runtime, with a dedicated Python event loop per bridge instance.

### Architecture

```
Tokio worker thread
       │
       ▼
future_into_py(py, async move { bridge.handle(...).await })
       │
       ▼
Python event loop (running in same thread, GIL held)
       │
       ▼
Python ASGI app (async) → streams response
       │
       ▼
Result returned to Rust future
```

### Key Points

1. **No `spawn_blocking` for async path** — The async bridge runs on the Tokio thread directly, avoiding thread pool contention
2. **GIL management** — `future_into_py` acquires the GIL, runs the Python future to completion, releases GIL
3. **Sync wrapper retained** — `handle_sync()` uses `asyncio.run()` for backward compatibility (tests, non-async callers)
4. **WebSocket bridge** — Uses same pattern via `pyo3_async_runtimes`

### Alternative Rejected: Dedicated Bridge Loop with Channel

A separate thread with its own asyncio loop communicating via channels was considered but rejected because:
- Adds latency (channel hop + thread switch)
- More complex state management (connection lifecycle across threads)
- Harder to debug and test
- `future_into_py` is purpose-built for this exact pattern

## Consequences

### Positive
- True async end-to-end: Tokio → Python async → Django ASGI → streaming response
- Lower latency: no thread pool hop for async path
- Simpler mental model: single-threaded async execution per request
- Leverages existing `pyo3_async_runtimes` dependency (already in Cargo.toml)

### Negative
- Requires Python 3.11+ for `pyo3_async_runtimes` tokio support (already minimum)
- GIL held during entire Python async execution (mitigated: IO-bound handlers yield via `await`)
- Sync callers still use `asyncio.run()` (acceptable for tests/legacy)

### Risks
- If Python handler blocks (sync DB call, heavy compute), it blocks the Tokio worker
- Mitigation: document that async handlers must be truly async; provide sync wrapper for blocking code

## Implementation Tasks

- PL-002: Verify Python `handle()` is async (already done)
- PL-003: Update Rust caller to use `future_into_py`
- PL-004: Add `handle_sync()` wrapper
- PL-005: Conformance tests for async bridge
- PL-006: CI matrix for http2+websocket+async combo

## Related

- PL-202 (django-fusion-adapter-integration): Original bridge decision (spawn_blocking)
- DF-024: Rust server blueprint
- DF-040: Rust backends documentation
