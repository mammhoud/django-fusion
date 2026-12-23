# Agent Impact

## Repository instruction scope

- The current source tree contains `tests/AGENTS.md`; inspect it before test changes.
- Recheck the repository root and every planned source directory for `AGENTS.md` in the implementation checkout. Do not infer that absent instructions remain absent after branch changes.
- No agent identity, connected runtime permission or file ownership is assumed.

## Proposed role/file ownership

| Role | Level | Owned paths | Responsibilities | Reviewer |
|---|---|---|---|---|
| Django Architect | L3 | `src/django_fusion/page/**`, `dx/fusion.py` | Blueprint, compiler, facade and contracts | Independent maintainer |
| Django Backend Engineer | L2-L3 | `routes/**`, `plugins/apis/**`, `fragments/**` | Resource adapters, resolvers, permissions | Django Architect |
| Integration Engineer | L2-L3 | `integrations/**`, `plugins/htmx/**`, `plugins/unpoly/**` | Renderer/provider adapters | Django Architect |
| Performance Engineer | L2-L3 | `builder/**`, data resolvers, benchmarks | Query budgets, serialization and cache review | Independent reviewer |
| QA/Security Engineer | L2-L3 | `tests/**`, security tests | Authorization, compatibility and regression matrix | Maintainer |
| Technical Writer | L2 | `docs/**`, changelog, migration guide | Usage examples and contract documentation | Maintainer |

Owners remain unassigned until actual agents/people and permissions are verified.

## Delegation rules

- Each parallel task receives bounded file ownership and a shared typed contract.
- Registry and renderer contract tasks are sequential before provider implementation.
- Security review is independent of the author of the permission implementation.
- No parallel edits to the same file without an explicit integration owner.
- Every handoff includes expected behavior, excluded paths, exact verification command and rollback notes.
