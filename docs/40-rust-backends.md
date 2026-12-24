# Optional Rust Backends (DF-040)

> **Status:** Shipped in 2.1.x · **Extras:** `rust-server`, `rust-client` · **Baseline:** Python ASGI + HTTPX

`django-fusion` ships two **optional** Rust backends as separate maturin-distributed wheels. They never gate a base install — the Python ASGI server (uvicorn/daphne) and `httpx.AsyncClient` remain the correctness baselines.

---

## Why Rust?

| Backend | Problem it solves |
|---------|-------------------|
| **rust-server** | Short-circuit static routes (health/status endpoints) without a Django round-trip; bounded response cache with TTL/LRU; HTTP/2 (M1) behind feature flag |
| **rust-client** | Persistent Tokio runtime + pooled `reqwest` client eliminates per-request runtime churn (measured 20 errors vs HTTPX 2 under 20-way concurrency) |

Both backends are **opt-in** via extras and degrade to clear errors when the native wheel is absent.

---

## rust-server — Optional ASGI Transport

### Install

```bash
pip install django-fusion[rust-server]
# Builds/installs django_fusion_rust_server wheel via maturin
```

### Launch

```python
from django_fusion.core.asgi_server import ServerLaunchConfig, launch

config = ServerLaunchConfig(
    host="127.0.0.1",
    port=8000,
    http2=False,                    # HTTP/1.1 (default)
    cache_ttl_seconds=60,           # Response cache TTL
    cache_max_entries=1000,         # LRU eviction threshold
    rust_routes=[                   # Static routes for RouteTrie
        {"path": "/healthz", "methods": ["GET"], "route_name": "health"},
        {"path": "/status", "methods": ["GET"], "route_name": "status"},
    ],
)

handle = launch(config, use_rust=True)
# Returns ServerHandle with .shutdown() and .get_metrics()
```

### What it does

1. **RouteTrie short-circuit** — Static GET paths (`/healthz`, `/status`) are matched in Rust and served directly with `X-Served-By: rust` header. Dynamic patterns (`/users/{id}`) fall through to Django.
2. **Bounded response cache** — GET responses cached with key `METHOD|path|query_hash`. TTL + LRU eviction. Exposed via `X-Cache: HIT/MISS`.
3. **Metrics** — Live counters: `requests_total`, `active_connections`, `bytes_received`, `bytes_sent`, `errors_total`, `uptime_seconds`.
4. **Graceful shutdown** — `SIGTERM`/`SIGINT` drains in-flight connections (bounded by `shutdown_timeout_seconds`).

### HTTP/2 (M1)

```python
config = ServerLaunchConfig(
    host="0.0.0.0",
    port=8443,
    http2=True,                     # Requires TLS
    tls_cert_path="/path/to/cert.pem",
    tls_key_path="/path/to/key.pem",
)
handle = launch(config, use_rust=True)
```

- Gated behind Cargo feature `http2` (off by default in CI).
- Falls back to HTTP/1.1 with a warning if feature not compiled.

### Runtime contract

| Python owns | Rust owns |
|-------------|-----------|
| Django middleware, auth, sessions, CSRF, ORM | HTTP/1.1 transport, ASGI scope/event plumbing |
| Application lifecycle | RouteTrie, ResponseCache, connection limits |

### Unavailable → clear error

```python
from django_fusion.core.asgi_server import RustServerUnavailableError, launch

try:
    handle = launch(config, use_rust=True)
except RustServerUnavailableError:
    # Fall back to uvicorn/daphne
    pass
```

---

## rust-client — Optional Outbound HTTP Client

### Install

```bash
pip install django-fusion[rust-client]
# Installs httpx + django_fusion_rust_client wheel
```

### Usage (sync)

```python
from django_fusion.core.http_client import Client
from django_fusion.core.http_client_rust import RustHttpBackend

client = Client(backend=RustHttpBackend())
resp = client.get("https://api.example.com/items", timeout=5.0)
print(resp.json())
client.close()
```

### Usage (async)

```python
from django_fusion.core.http_client import Client
from django_fusion.core.http_client_rust import RustHttpBackend

async with Client(backend=RustHttpBackend()) as client:
    resp = await client.aget("https://api.example.com/items", timeout=5.0)
    print(resp.json())
```

### Available methods (both sync + async)

| Sync | Async |
|------|-------|
| `request()` | `arequest()` |
| `get()` | `aget()` |
| `post()` | `apost()` |
| `put()` | `aput()` |
| `patch()` | `apatch()` |
| `delete()` | `adelete()` |

### Connection pooling (the key feature)

The Rust backend uses a **single global Tokio runtime + pooled `reqwest.Client`**:

```rust
// In rust-client/src/lib.rs — created once at module load
static RUNTIME: Lazy<Runtime> = Lazy::new(|| {
    tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
        .expect("Failed to create Tokio runtime")
});

static HTTP_CLIENT: Lazy<ReqwestClient> = Lazy::new(|| {
    ReqwestClient::builder()
        .pool_max_idle_per_host(16)
        .pool_idle_timeout(Duration::from_secs(90))
        .tcp_keepalive(Duration::from_secs(60))
        .build()
        .expect("Failed to create pooled reqwest Client")
});
```

This avoids the per-request runtime/client creation that caused **20 connection errors vs HTTPX's 2** under 20-way concurrency (PL-184 performance report).

### Unavailable → clear error

```python
from django_fusion.core.http_client import HttpClientBackendUnavailableError
from django_fusion.core.http_client_rust import RustHttpBackend

try:
    backend = RustHttpBackend()
except HttpClientBackendUnavailableError:
    # Fall back to HttpxBackend
    from django_fusion.core.http_client import HttpxBackend
    backend = HttpxBackend()
```

---

## Configuration Reference

### ServerLaunchConfig (asgi_server.py)

```python
@dataclass(frozen=True)
class ServerLaunchConfig:
    host: str = "127.0.0.1"
    port: int = 8000
    max_body_bytes: int = 10 * 1024 * 1024
    max_concurrency: int = 256
    shutdown_timeout_seconds: float = 30.0
    # Rust-specific
    rust_routes: Optional[list[dict]] = None
    http2: bool = False
    tls_cert_path: Optional[str] = None
    tls_key_path: Optional[str] = None
    cache_ttl_seconds: int = 60
    cache_max_entries: int = 1000
```

### Rust cache control (rust_cache.py)

```python
from django_fusion.core.rust_cache import (
    set_cache_ttl,
    set_cache_max_entries,
    invalidate_cache,
    invalidate_path,
    get_cache_stats,
    is_cache_healthy,
)

# Requires an active Rust server (launched with use_rust=True)
set_cache_ttl(300)                    # Change default TTL
set_cache_max_entries(5000)           # Change LRU limit
invalidate_cache("/healthz")          # Substring match on key
invalidate_path("/api/")              # All entries for path prefix
stats = get_cache_stats()             # {entries, hits, misses, evictions}
healthy = is_cache_healthy()          # Miss rate < 90%, eviction rate < 50%
```

### URL pattern export (rust_routes.py)

```python
from django_fusion.core.rust_routes import export_django_urlpatterns_json

# Extracts static GET routes from Django's urlpatterns
routes_json = export_django_urlpatterns_json()
# [
#   {"path": "/healthz", "methods": ["GET"], "route_name": "health"},
#   {"path": "/status", "methods": ["GET"], "route_name": "status"},
# ]
```

---

## Testing

### Rust unit tests

```bash
cd libs/django-fusion/rust-server
cargo test --lib        # 14 tests: RouteTrie, ResponseCache

cd libs/django-fusion/rust-client
cargo test --lib        # 0 tests (integration via Python)
```

### Python contract tests

```bash
cd libs/django-fusion
pytest tests/test_asgi_server_contract.py -v     # 19 tests (M0 HTTP/1.1)
pytest tests/test_http_client_rust.py -v         # 6 tests
pytest tests/test_rust_short_circuit.py -v       # 6 tests
pytest tests/test_async_http_client.py -v        # 18 tests
pytest tests/test_http_client_rust_pool.py -v    # 8 tests
```

---

## Performance Notes

> **No unverified claims.** The following are measured results from PL-184.

| Metric | HTTPX | Rust client | Notes |
|--------|-------|-------------|-------|
| Outbound p50 | ~14ms | ~7ms | Same endpoint, 20 concurrent |
| Error rate | 2 | 20 (before pooling) → 0 (after) | Per-request runtime was the culprit |

**HTTP/1.1 conformance (M0):** 19/19 tests green in `test_asgi_server_contract.py::TestRustServerConformance`.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `RustServerUnavailableError` | Wheel not built/installed | `pip install django-fusion[rust-server]` (requires Rust toolchain + maturin) |
| `HttpClientBackendUnavailableError` | rust-client wheel missing | `pip install django-fusion[rust-client]` |
| Linker errors on macOS | Python 3.13 vs 3.12 mismatch | Use `PYO3_PYTHON=/usr/local/bin/python3 maturin develop` |
| `X-Served-By: django` on static route | Route not in `rust_routes` or dynamic pattern | Add static route to `ServerLaunchConfig.rust_routes` |
| Cache always MISS | TTL expired or cache full | Check `get_cache_stats()`, adjust `cache_ttl_seconds` / `cache_max_entries` |

---

## Remarks & Notes

- **Base install unaffected** — neither extra adds Rust code to the Python package; they are separate wheels.
- **CI verified** — `.github/workflows/rust-server-wheels.yml` builds wheels for Linux/macOS and runs HTTP/1.1 conformance.
- **HTTP/2 is M1** — gated, off by default, behind `http2` Cargo feature + TLS. Not in the M0 conformance gate.
- **No monorepo paths** — these docs reference `src/django_fusion/core/asgi_server.py`, `http_client.py`, `http_client_rust.py`, `rust_routes.py`, `rust_cache.py` only.

---

## Related

- [DF-009 Health checks](09-health.md) — `/health/` endpoint used by RouteTrie example
- [DF-007 Configuration](07-configuration.md) — Dynaconf settings for server params
- [DF-018 Render contract](18-render-contract.md) — `X-Served-By` header as render-mode signal

## Benchmarks (PL-011 / PL-012 / PL-013)

End-to-end Django request benchmarks live in `scripts/bench_http.py`. The script
measures a real request through **Django middleware → auth → API framework →
FusionApiViewset → view** and compares server transports:

* **wsgiref** (stdlib) — the baseline Django app path, always available.
* **uvicorn** — same Django app served by uvicorn (when installed).
* **rust-server** — same app through the optional Rust ASGI transport (when built).

Run::

    python scripts/bench_http.py --workload full-stack --concurrency 10 --repeat 20
    python scripts/bench_http.py --workload full-stack --format json > performance-report.json

Results include p50/p95/p99 latency, mean/min/max, error counts, bytes sent/received,
wall-clock time, and peak RSS. The pre-Bolt baseline reference (PL-013) is the
wsgiref-served Django app: every new server transport must match or improve on its
p50/p95/p99 before replacing it as the default path.

### Pre-Bolt baseline reference (PL-013)

The baseline is a `django_fusion.comp`-backed Django app with
`SessionMiddleware` + `AuthenticationMiddleware`, serving `/api/groups/` through
`FusionApiViewset` over `auth.Group` (no tenant scoping), run under wsgiref on
an ephemeral localhost port. Warm-up: 10 requests. This is the reference every
benchmark comparison is measured against.

## Install matrix (PL-014)

`scripts/clean_install_matrix.py` verifies `pip install django-fusion` works from
a clean virtualenv for every extras combination:

* `base` — no extras
* `httpx` — `rust-client` (HTTPX transport)
* `api` — `api` (PyJWT)
* `tables` — `tables` (django-tables2)
* `rust-server` — `rust-server`
* `all` — `api`, `tables`, `rust-client`

Run::

    python scripts/clean_install_matrix.py --combo all

Each combo creates a fresh venv (via `uv venv --seed`), installs django-fusion
from the local source tree, verifies `import django_fusion`, and checks extras
imports (httpx, PyJWT, django-tables2). Exit code is non-zero if any combo fails.

## Security scanning (PL-015 / PL-016)

Dependency vulnerability scanning is part of CI:

| Scan | Covers | CI job |
|------|--------|--------|
| `pip-audit --desc` | Python dependencies | `pip-audit` |
| `cargo audit` | Rust dependencies | `cargo-audit` |

Both run on PRs and pushes to `generic`/`main`. A finding on a high/critical
vulnerability fails the job; known false positives are allowlisted per-run.

---

## Related