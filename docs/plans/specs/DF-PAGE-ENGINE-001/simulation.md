# Simulation — Expected Runtime and Failure Modes

## Happy path: Model-backed resource

1. Developer declares `fusion.resource(Order)`.
2. Compiler inspects model metadata without evaluating data.
3. Resource adapter configures existing ModelViewset/API viewset according to provider choice.
4. Explicit field allowlists, filters, pagination and actions are validated.
5. Request arrives; tenant/object queryset is scoped before filtering.
6. Existing permission hooks authorize list/detail/write/action operations.
7. Provider renders the full page or returns the explicit API response.
8. Tests verify route behavior, query count and permission outcomes.

## Happy path: Composed dashboard

1. Developer declares page layout, components, data sources and asset requirements.
2. Blueprint validates component descriptors, region positions and provider capabilities.
3. Data resolvers execute request-scoped services/querysets.
4. Existing component renderer and asset resolver produce the page.
5. HTMX/Unpoly requests select fragment behavior without changing the page's data contract.

## Optional Inertia path

1. Compatibility spike verifies the adapter package against supported Django/Python versions.
2. Optional provider maps a validated blueprint to Inertia component name and allowlisted props.
3. Django retains routing, ORM, auth, CSRF, validation, redirects and authorization.
4. Client receives only serialized props intended for that component.
5. If the optional dependency is missing, importing core django-fusion still succeeds.

## Failure modes and required behavior

| Failure | Expected behavior | Verification |
|---|---|---|
| Unknown component | Validation error before response | Blueprint validation test |
| Duplicate registry identity | Deterministic registration error | Registry adapter test |
| Unsupported provider capability | Explicit configuration error | Provider capability test |
| Invalid filter/order field | Reject request using allowlist | API/resource test |
| Unauthorized object/action | 403/404 according to established policy | Direct invocation tests |
| Cross-tenant ID | No data leakage | Tenant isolation tests |
| Unbounded queryset | Pagination cap and query budget | Query-count tests |
| Inertia missing | Core imports and Django provider remain usable | Optional dependency isolation test |
| Renderer exception | Safe public error; full diagnostic in server log | Error contract test |
| Wagtail subclass/preview | Existing BuilderRenderer lifecycle retained | Wagtail regression suite |

## Performance model

Expected improvements are hypotheses until measured:
- Avoid eager queryset evaluation and repeated model metadata introspection.
- Cache immutable compiled blueprints with explicit version/invalidation.
- Batch component/asset descriptor lookups.
- Apply select_related/prefetch_related only from explicit, tested hints.
- Paginate before serialization.
- Avoid repeated renderer capability negotiation per component.
- Keep permissions and tenant data request-specific.

## Rollback

- Keep the new API opt-in until compatibility tests pass.
- Preserve old public entry points and route contracts.
- Use adapters as the migration boundary.
- Do not remove deprecated paths in the same release that introduces their replacement.
- If provider tests fail, disable only that provider; Django template rendering remains the baseline.
