# Documentation Impact

| Document | Planned change | Trigger | Verification |
|---|---|---|---|
| `docs/02-architecture.md` | Add Page Engine composition and provider architecture | After contract implementation | Link/build checks and code parity |
| `docs/03-component-system.md` | Explain descriptor adapters while preserving component/fragment distinction | After registry adapters | Existing examples still valid |
| `docs/17-integration-modes.md` | Explain Django/HTMX/Unpoly/JSON and optional Inertia providers | After provider decisions | Runnable integration tests |
| `docs/18-render-contract.md` | Link shared renderer protocol without changing current slot/prop contract | After renderer tests | Render contract regression suite |
| `docs/35-object-api.md` | Add stable page/resource methods | After public API approval | Signature/example tests |
| `docs/36-cheatsheet.md` | Add quick recipes and decision guide | After examples are runnable | Link and snippet checks |
| `docs/37-cookbook.md` | Add dashboard, CRUD, analytics, storefront and Wagtail usage | After end-to-end tests | Execute examples |
| `docs/39-migration-guide.md` | Update only approved deprecations and replacement map | After G1 decisions | Lifecycle linter |
| `docs/40-rust-backends.md` | Clarify transport/backend boundary only if page provider design needs it | After architecture review | Documentation/code parity |
| `docs/support-matrix.md` | Match Python/Django/Wagtail claims to CI | After PL-314 | CI matrix parity |
| `docs/INDEX.md`, `docs/README.md` | Add new canonical docs | After docs accepted | Markdown link checker |
| `CHANGELOG.md`, `docs/upgrade-guide.md` | Record shipped behavior and migration instructions | Release gate only | Package build and release review |

The plan directory itself is planning documentation, not a replacement for shipped package documentation.
