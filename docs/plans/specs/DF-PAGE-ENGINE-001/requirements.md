# Requirements

## Functional requirements

| ID | Requirement | Priority | Acceptance |
|---|---|---|---|
| REQ-001 | Inventory current public APIs, providers, registries, CRUD and page-building capabilities | P0 | Usage map links each capability to symbols, tests, docs and consumers |
| REQ-002 | Map existing capabilities to real product use cases | P0 | At least six validated use cases with reuse/gap decisions |
| REQ-003 | Verify completed django-bolt removal and map former responsibilities to native replacements | P0 | No runtime imports/extras; migration docs and replacement tests verified |
| REQ-004 | Maintain evidence-backed deprecation lifecycle and cross-plan reconciliation | P0 | Every record has provenance, uncertainty and consumer impact |
| REQ-005 | Define typed page blueprint and deterministic compiler | P1 | Invalid definitions fail before request execution |
| REQ-006 | Expose concise `fusion.page()` API | P1 | Simple page requires a small declaration and compiles to current contracts |
| REQ-007 | Expose concise `fusion.resource()` API | P1 | Delegates CRUD to existing ModelViewset/API viewsets |
| REQ-008 | Support data, layout, navigation, assets, components, actions and permissions | P1 | Blueprint validation and integration tests cover each field |
| REQ-009 | Support renderer providers without duplicating render logic | P1 | Django, HTMX, Unpoly and JSON providers retain their contracts |
| REQ-010 | Evaluate optional Inertia integration | P2 | Compatibility report; no mandatory dependency |
| REQ-011 | Preserve Wagtail Builder and legacy component/fragment APIs | P0 | Existing regression suites pass |
| REQ-012 | Improve safe errors, query behavior and bounded serialization | P1 | Security tests and measured query/performance budgets |
| REQ-013 | Keep runtime/support documentation aligned with CI | P1 | Support matrix matches actual workflow matrix |
| REQ-014 | Publish migration and cookbook examples for existing and new usage | P1 | Every new public method has examples and upgrade guidance |
| REQ-015 | Track implementation and leaf follow-ups with evidence | P0 | Progress and followups are complete before close |

## Non-functional requirements

- No new mandatory runtime dependency for page composition.
- Lazy optional provider imports and settings-safe package imports.
- Typed public API and stable error contracts.
- Server-side permission enforcement; UI visibility is never authorization.
- Tenant/object scope applied before filtering, pagination and serialization.
- No unbounded materialization of model/queryset results in public list endpoints.
- Backward compatibility for current component, fragment, API, asset and Wagtail contracts.
- Benchmark claims must come from reproducible measurements; estimates remain labelled estimates.
- No speculative deprecation dates or fabricated usage metrics.

