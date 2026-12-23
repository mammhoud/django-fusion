# Django Fusion Page Engine, Usage Discovery & Deprecation Reconciliation

**Spec:** `DF-PAGE-ENGINE-001`  
**State:** Designed, pending review  
**Profile:** Deep + gated  
**Branch:** `plan/page-engine-usage-deprecation`  
**Base:** `generic` at `ab2a5328233f3a2f4a94244dbd728970cb6649ff`  
**Task range:** `PL-274`–`PL-322`  
**Scope:** Page composition API, reuse/adoption of existing capabilities, deprecation reconciliation, performance/security improvements and follow-ups.

## Purpose

Extend the existing Django Fusion architecture with a concise full-page composition API without creating duplicate component, CRUD, API, routing, rendering, asset or Wagtail systems. First discover where current capabilities are already used and where they can satisfy real product use cases; then implement only the missing orchestration and adapters.

This plan also adds a source-evidence-driven review of expected deprecations and replacement opportunities. A forecast is not an announcement: no active API is to be removed or labelled deprecated without a verified decision and consumer-impact analysis.

## Canonical documents

- [Use case](usecase.md)
- [Analysis and repository findings](analysis.md)
- [Existing capability usage matrix](usage-matrix.md)
- [Deprecation and replacement register](deprecations.md)
- [Requirements](requirements.md)
- [Implementation plan](plan.md)
- [Progress](progress.md)
- [Project design](project-design.md)
- [Simulation](simulation.md)
- [Requirement coverage](requirement-coverage.md)
- [Agent impact](agent-impact.md)
- [Documentation impact](docs-impact.md)
- [Follow-ups](followups.md)
- [Learning log](_learning-log.md)
- [Evidence manifest guide](evidence/README.md)
- [Metadata](meta.json)

## Non-negotiable decisions

1. Reuse `ModelViewset`, the Django-native API router/viewsets, forms/tables, component and fragment systems, asset stacks, HTMX/Unpoly adapters, and Wagtail Builder.
2. Keep component and fragment registries distinct where their lifecycle and rendering semantics differ; bridge them through typed descriptors/adapters rather than merging registries.
3. `fusion.page()` and `fusion.resource()` are proposed public APIs only. Both must compile to existing contracts and remain small, typed and lazy.
4. Inertia is an optional provider experiment, never a mandatory dependency or the only page renderer.
5. Preserve Django templates, HTMX, Unpoly, JSON/API and Wagtail behavior. Preserve asset API v1 unless a separately approved, evidence-backed sunset is created.
6. Treat django-bolt source removal as completed in the current branch history; verify replacement coverage and remove only stale documentation ambiguity. Do not reintroduce it or add a compatibility layer.
7. Do not mark `django-block` entry-point naming, Wagtail, Python/Django support, asset v1, `ModelViewset`, or BuilderPage deprecated merely because they are candidates for review.
8. No implementation is included in this plan branch. Source changes require Gate G0/G1 approval and later task verification.

## Gates

| Gate | Outcome | Exit evidence |
|---|---|---|
| G0 | Repository baseline and actual feature usage | Source inventory, usage matrix, evidence snapshot |
| G1 | Deprecation/replacement decisions | Lifecycle register, consumer graph, no unsupported dates |
| G2 | Shared page contracts | Typed blueprint, composer and renderer contract tests |
| G3 | Short public APIs | Real resource/page examples and regression tests |
| G4 | Provider integrations | Existing renderers pass; optional Inertia compatibility verified |
| G5 | Security, performance and compatibility | Permission tests, query budgets, CI matrix and benchmarks |
| G6 | Docs, migration and closeout | Docs checks, progress, follow-ups and learning log |

## Current delivery state

- Branch created from the inspected `generic` head.
- Plan artifacts are added on this branch: 18 files covering use case, analysis, requirements, 49 tasks, usage and deprecation registers, progress, design, simulation, impact, evidence and follow-ups.
- No Python, Rust, JavaScript, template, test or package source files have been changed by this plan update.
- No feature is claimed implemented by this plan.
