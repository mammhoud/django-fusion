# django-fusion documentation

django-fusion is a Django + Wagtail library for building server-rendered pages
out of typed components, declarative routes, and HTMX fragments — with the same
views able to answer as full HTML, a fragment, or JSON.

This folder is the **reference set for the package**. It describes what the code
does, how to use it, and what to check when it misbehaves. It is not a roadmap:
nothing here is a promise of future work.

## Start here

| If you want to… | Read |
|---|---|
| Install and render the first component | [`01-getting-started.md`](01-getting-started.md) |
| Understand how the pieces fit | [`02-architecture.md`](02-architecture.md) |
| Learn the component system | [`03-component-system.md`](03-component-system.md) and [`04-component-tag.md`](04-component-tag.md) |
| Declare URLs and viewsets | [`05-routing.md`](05-routing.md) |
| Add forms and tables | [`06-forms-and-tables.md`](06-forms-and-tables.md) |
| Know every setting | [`07-configuration.md`](07-configuration.md) |
| Look up a symbol | [`08-api-reference.md`](08-api-reference.md) |
| Serve assets | [`16-assets.md`](16-assets.md) |
| Understand the HTML/JSON/fragment contract | [`17-integration-modes.md`](17-integration-modes.md) and [`18-render-contract.md`](18-render-contract.md) |
| See the full doc map | [`INDEX.md`](INDEX.md) |

## The numbered set (`DF-NNN`)

`DF-001` … `DF-023` are stable, citable reference chapters. Their IDs never change
even when a filename does; other docs link them as “DF-016”, not by path.
[`INDEX.md`](INDEX.md) is the source of truth for the set.

| Range | Topic |
|---|---|
| DF-001 – DF-002 | Getting started, architecture |
| DF-003 – DF-006 | Components, `{% comp %}`, routing, forms & tables |
| DF-007 – DF-009 | Configuration, API reference, health checks |
| DF-010 – DF-015 | Wagtail, best practices, examples, troubleshooting, FAQ, viewflow mapping |
| DF-016 – DF-019 | Assets, integration modes, render contract, OpenAPI & filtering |
| DF-020 – DF-022 | Language contract, landing builder, template fields |
| DF-023 | Build and publish to PyPI |

## Auxiliary reference

| File | Answers |
|---|---|
| [`00-package-guide.md`](00-package-guide.md) | What the package layout is, how it is consumed, how to develop it |
| [`COMPONENT_CASE_STUDIES.md`](COMPONENT_CASE_STUDIES.md) | What a real component looks like end to end |
| [`COMPONENT_FORMS_TABLES.md`](COMPONENT_FORMS_TABLES.md) | Forms & tables usage in detail |
| [`DESIGNER_MCP.md`](DESIGNER_MCP.md) | The interactive designer MCP surface |
| [`WEBSITE_MCP.md`](WEBSITE_MCP.md) | The website/webapp review MCP tools |
| [`support-matrix.md`](support-matrix.md) | Which Python/Django/Wagtail combinations are tested |
| [`glossary.md`](glossary.md) | One definition per term |
| [`upgrade-guide.md`](upgrade-guide.md) | What a consumer must change per release |

## Conventions

- **Plain Markdown.** No emoji headers, no frontmatter — this tree ships in the
  sdist and is read on GitHub and PyPI.
- **`DF-NNN` IDs are stable.** Add the row to `INDEX.md` before writing the file.
- **Every code block names its source** (`src/django_fusion/...`) so it can be
  verified rather than believed.
- **Status rows are honest.** A doc is ✅ only when the file exists with real
  content.
- **Links are tested.** `tests/test_docs_links.py` fails the build on a dangling
  relative link.

## Remarks & Notes

- `docs/` is authored, not generated. Never edit generated output instead of its
  source.
- This folder is part of the published package; anything added here ships to
  PyPI consumers. Internal-only notes and forward work belong in the workspace
  plan registry, not here.
- A feature is documented only when it ships. If a setting is not in
  `07-configuration.md` or a symbol is not in `08-api-reference.md`, treat it as
  internal or absent.

## Tips

- Search by `DF-NNN` when a cross-reference points at a chapter.
- Read `03-component-system.md` and then `COMPONENT_CASE_STUDIES.md`; the second
  is where the abstractions become concrete.
- For a regression, start at `13-troubleshooting.md` and then `14-faq.md`; both
  are mined from real test failures.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| A link works locally, fails in the sdist | file renamed without updating `INDEX.md` | run `pytest tests/test_docs_links.py` |
| Docs describe a setting that does nothing | prose drifted from the code | verify it in `07-configuration.md` and the source |
| Two docs disagree | one predates a rename | the numbered chapter wins; fix the older doc |
