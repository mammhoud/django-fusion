# Upgrade guide

How to move a project from one django-fusion release to the next, and how to
write the section for a release you are cutting.

> **The rule:** `CHANGELOG.md` says *what* changed. This file says *what you must
> do about it*. A release with a breaking change and no section here is not
> ready to publish.

## How to upgrade

1. Read the section for your target release below.
2. Read `CHANGELOG.md` for the exact entries.
3. Run your project’s checks, then `pytest` on the library against your project’s
   Django version (`uv run --extra test pytest`).
4. Search your templates for any renamed tag or setting named in the section.
5. Search your Python for the deprecated imports; replace them, do not silence
   the warning.

## Unreleased — Django-native API router (django-bolt removed)

**Breaking.** The `django-bolt` bridge and its `bolt` extra are removed. The API
path is Django-native; the full API reference is in
[DF-019 OpenAPI & filtering](19-openapi-and-filtering.md).

- Replace `from django_fusion.plugins.apis.bolt import build_bolt_api` with
  `from django_fusion.plugins.apis.router import ApiRouter`; register endpoints
  with `@api.get(...)` / `@api.post(...)` and mount `api.as_urlpatterns()` in
  `urlpatterns`. See DF-019 for the `ApiRouter` + `spec_from_router` example.
- Replace the `bolt` extra with `api` (token auth helpers, pulls `PyJWT`) in
  your dependencies: `django-fusion[api]`. Optional Rust backends are separate
  extras: `rust-client` (HTTPX remains the default/correctness baseline) and
  `rust-server` (Python ASGI remains the reference path).
- Replace any custom MCP router built on the Bolt bridge with the Django-native
  routers from `django_fusion.tasks.mcp_router`,
  `django_fusion.plugins.designer.mcp_router`, or
  `django_fusion.mcp.fusion_router`. Django sessions, CSRF and permissions
  remain the authorization authority.
- Remove any `django_bolt`, `msgspec`, or Bolt-specific settings from your
  project configuration; verify with
  `rg -n "django[_-]bolt|BoltAPI|build_bolt_auth" .`.

## Unreleased — CRUD permissions on FusionApiViewset (PL-007–PL-010)

**Non-breaking.** `permission_classes` is now supported on `FusionApiViewset`
and is checked in every HTTP handler (`get`, `post`, `put`, `patch`, `delete`).
Four permission classes ship: `BasePermission` (protocol), `IsAuthenticated`,
`DjangoModelPermissions`, `DjangoObjectPermissions`. `PermissionDenied` is
caught and converted to a 403 JSON response.

No consumer action required unless you want to enforce permissions. Opt in::

    class GroupViewset(FusionApiViewset):
        model = Group
        permission_classes = [IsAuthenticated, DjangoModelPermissions]
        read_fields = ("id", "name")
        write_fields = ("name",)
        required_fields = ("name",)

See [DF-005 Routing](05-routing.md) for the full `FusionApiViewset` reference.

## Unreleased — Full-stack benchmarks, install matrix, security scanning (PL-011–PL-016)

**Non-breaking.** These are tooling additions only; no consumer change required.

- `scripts/bench_http.py` gains a `--workload full-stack` mode (PL-011/012/013)
  that measures a real Django request through middleware → auth → API → view.
  Compare server transports with `--server uvicorn` / `--server rust`.
- `scripts/clean_install_matrix.py` (PL-014) verifies clean `pip install` for
  all extras combinations (`base`, `httpx`, `api`, `tables`, `rust-server`,
  `all`). Run before cutting a release.
- CI gains `pip-audit` (Python deps, PL-015) and `cargo audit` (Rust deps,
  PL-016) jobs. Both fail on high/critical vulnerabilities.
- `make verify` (PL-017) runs `test`, `lint`, `cargo check`, `dist`, and
  `check-dist` as a single release gate.

## 2.0.x

No consumer action required beyond the usual. Verify the version is consistent:

```text
pyproject.toml            version = "2.0.2"
src/django_fusion/__init__.py   __version__ = "2.0.2"
CHANGELOG.md              ## [2.0.2]
```

If those three disagree, stop and fix the release, do not upgrade a project onto
it. See [DF-023 Publishing](23-publishing.md).

## 0.5.0 — slot and prop render contract

**Breaking.** The slot/prop rendering contract changed; the full description is in
[DF-018 Render contract](18-render-contract.md). Consumer actions:

- Re-check components that mutate props during render — props are now resolved per
  render and must not append to the definition.
- Re-check templates that relied on slot content bleeding into sibling scopes.
- Run the component snapshot tests in your project after upgrading.

## Writing a release section

Use this shape so every section is scannable:

```markdown
## X.Y.Z — short title

**Breaking / Non-breaking.**

- What changed, in one line.
- What the consumer must do, in one line.
- Link the DF chapter that explains it.
```

Rules:

- Put **Breaking** in bold at the top of the section. Never bury it.
- One bullet per action. “Update your templates” is not an action; “replace
  `fusion_render_first` with `fusion_approach` in settings” is.
- Link the chapter, not the source file. Source paths move; `DF-NNN` does not.
- If the answer is “nothing to do”, say that explicitly — silence reads as an
  oversight.

## Remarks & Notes

- The library follows semver for the public import paths listed in
  `08-api-reference.md` and `__init__.py`. Anything else is internal and may move
  in a minor.
- Deprecations live for at least one minor release before removal. A warning that
  names the replacement is the minimum; a warning that says “deprecated” is not.
- Pre-1.0 releases are allowed to break; the section still has to exist.

## Tips

- Upgrade one minor at a time when a section says “Breaking”; skipping versions
  makes a failure impossible to attribute.
- Grep your project for the old name before you upgrade, not after the error.
- Keep a project-side `UPGRADE.md` that records which version you are on and why
  you stopped — future you will need it.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Version mismatch errors after install | the three version strings disagree | see 2.0.x above |
| A deprecation warning appears in logs forever | nobody actioned it | schedule the rename in the same sprint as the upgrade |
| Tests pass but templates break | Python was updated, templates were not | grep templates for renamed tags |
