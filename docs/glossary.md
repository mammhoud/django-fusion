# Glossary

One definition per term, written the way the code uses it. If a term here and a
chapter disagree, this file is wrong — fix it. Only **shipped** vocabulary is
defined here; proposed terms are documented with the work that introduces them.

## Rendering

**Component** — a template with typed props, named slots, and a registry entry,
rendered with `{% comp "name" %}`. Lives under a component directory, not a
generic `templates/` dump.

**Prop** — a declared, typed input to a component (`{% prop %}`). Props are
resolved per render and never mutate the component definition.

**Slot** — a named region a caller fills (`{% slot %}`). A component with no slot
content renders its default block.

**Var** — a template-local binding (`{% var %}`) scoped to one component render.

**Fragment** — an HTML region addressable over HTTP by a dotted name
(`"blog.fragments.post_list"`). A fragment request returns just that region; a
full request returns the page around it.

**Fragment name** — the dotted identifier for a fragment. Use `fragment_name`
consistently as both the identifier and the context key.

**Skeleton** — placeholder markup shown while a fragment or page is loading.
Configured through `FUSION_SKELETON` / `HTMX_SKELETON`.

## Routing

**Site / Application** — the top-level URL composition units. `Application` groups
viewsets under a namespace; `Site` mounts applications.

**Viewset** — a declarative class that owns a URL subtree and its handlers.
`ModelViewset` adds model CRUD.

**Route** — a single URL rule attached to a viewset (or a `RoutedComponent`).

**RoutedComponent** — a component that is also a routable endpoint.

**FragmentComponent** — a routed component that returns a fragment, with
`oob_fragments`, `paginate_by`, and `htmx_only` conveniences.

## Render contract

**Render mode / render-first** — how a view answers: rendered HTML or a data
payload. The code and `docs/18-render-contract.md` use these names; treat them as
the canonical vocabulary.

**Surface** — the concrete output a request receives: full page, fragment, or
data payload.

**OOB (out-of-band)** — an extra fragment in the same response, swapped into a
different element (`hx-swap-oob`).

## Assets

**Asset manifest** — the JSON description of which CSS/JS a page needs. It merges
`FUSION_ASSETS` with webpack output and the component manifest.

**Component assets** — CSS/JS co-located with a component, optionally lazy-loaded
(`FUSION_COMPONENT_ASSETS`).

**Pipeline** — the object that reads `FUSION_PIPELINE` and resolves webpack,
component-manifest, and static-path settings (`AssetPipelineOptions`).

## Configuration

**Project config cascade** — the layered YAML/env configuration read by
`config.project` (`FUSION_*` settings, base-URL resolution).

## Background work & integrations

**Task** — a registered callable dispatched through the task registry and a
backend (Dramatiq or in-process).

**Job** — a dispatched task invocation with logging (`dispatch_job`).

**MCP router** — a Model Context Protocol surface exposing tools/resources,
requiring the `bolt` extra.

**Plugin** — an optional integration discovered through the plugin catalog
(`plugins/catalog.py`); each has capabilities and request signals.

**HTMX details** — the parsed `HX-*` request headers (`HtmxDetails`).

**SSE** — Server-Sent Events streamed from a view (`ServerSentEvent`, `SSEMixin`).

## Remarks & Notes

- “Component” never means a front-end framework component here. If you mean React
  or Vue, say “island” or name the framework.
- “Fragment” is both the HTML region and the request type; the context makes it
  clear, but prefer “fragment request” when the distinction matters.
- A term that only appears in a proposal is not added here. Documenting unshipped
  vocabulary is how drift starts.

## Tips

- When a term feels overloaded, check whether the code has two concepts behind
  one word.
- Link the chapter that defines a term rather than redefining it inline.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| A reader expects React components | “component” reads like a front-end term | point them at `03-component-system.md` |
| Docs and code use different words for one thing | a rename landed halfway | use the code’s current word and note the intended one |
