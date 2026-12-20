# Support matrix

> **Status:** Maintained · **Covers:** django-fusion 2.0.x
> **Verified by:** `.github/workflows/ci.yml` (the only column that counts)

“Supported” means the combination is tested in CI on every commit. “Declared”
means the metadata allows it but nothing proves it. Do not claim a combination
is supported because it happens to work on your machine.

## Runtime

| Component | Declared | CI-verified | Notes |
|---|---|:---:|---|
| Python | `>=3.11` | 3.11, 3.12 | 3.13 is advertised in classifiers but not in the matrix |
| Django | `>=4.2` | 4.2, 5.2 | 5.0/5.1 are advertised classifiers, covered by the 5.2 run |
| Wagtail | unpinned (`wagtail`) | — | **Not in the CI matrix**; pin the minor before claiming support |

## Optional extras

Install an extra only when you use the feature it guards; a base install must
keep working without it.

| Extra | Pulls | Enables |
|---|---|---|
| `webpack` | `django-webpack-loader>=3.2.3` | `{% render_bundle %}`, webpack manifest reads |
| `tables` | `django-tables2>=2.7` | Tables2 adapter |
| `auth` | `django-allauth>=65` | allauth integration (`contrib.auth`) |
| `api` | `PyJWT>=2.8` | Django-native API router auth helpers, token users, OpenAPI spec |
| `tasks` | `dramatiq[redis]`, `apscheduler` | Task backends and scheduling |
| `rust-client` | `httpx>=0.27` | Optional Rust outbound HTTP client backend (HTTPX remains the correctness baseline) |
| `rust-server` | — (Python side, compiled binary separate) | Optional Rust ASGI transport server launcher contract; wheel builds and HTTP/1.1 conformance verified in `.github/workflows/rust-server-wheels.yml` |
| `test` | `pytest`, `pytest-django`, `pytest-cov`, `hypothesis` | Test suite |
| `dev` | `build`, `twine`, `ruff`, `test` deps | Release tooling |

## JS toolchain

| Piece | Requirement |
|---|---|
| `js/fusion-js` | Node 20+; build with the package scripts |
| Optional HTMX/Alpine runtime | Not bundled by default; bring your own script tag |

## Backing services

The library itself needs none. Features that need a service:

| Feature | Requires |
|---|---|
| Background tasks | a Dramatiq broker (Redis) **or** the in-process backend |
| Scheduled tasks | APScheduler |
| Cache-backed utilities | any Django cache backend |
| Health `/health/db/` | a configured database |

## Remarks & Notes

- The CI matrix is the contract. Adding a classifier without adding a matrix entry
  is a documentation bug, not a support promise.
- The `api` extra only pulls `PyJWT`; the router, schemas and MCP routers work on
  Python 3.11 without native dependencies. The optional Rust backends ship as
  separate crates and never gate a base install.
- Wagtail is a hard dependency today, so every install pulls it even for a
  non-Wagtail Django project. That is tracked, not fixed.

## Tips

- Test against the **lowest** supported Django you claim, not the newest.
- `uv run --extra test pytest` is the same command CI runs; use it before a PR.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `ImportError` on a clean install | a module imported an extra at import time | guard the import and degrade to a skip |
| Rust backend missing | the optional native wheel or binary is not installed | the Python HTTPX/ASGI path is the baseline; the adapter reports unavailable and callers fall back |
| Wagtail upgrade breaks tests | Wagtail is unpinned | pin the minor and add it to the matrix |
