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

## 2.0.x

No consumer action required beyond the usual. Verify the version is consistent:

```text
pyproject.toml            version = "2.0.2"
src/django_fusion/__init__.py   __version__ = "2.0.2"
CHANGELOG.md              ## [2.0.2]
```

If those three disagree, stop and fix the release, do not upgrade a project onto
it. See [DF-023 Publishing](./23-publishing.md).

## 0.5.0 — slot and prop render contract

**Breaking.** The slot/prop rendering contract changed; the full description is in
[DF-018 Render contract](./18-render-contract.md). Consumer actions:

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
