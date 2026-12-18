# Custom Forms, Tables, HTMX & Alpine.js — DF-032

> Status: **Implementation guide + improvement blueprint**.
> This guide documents current public surfaces and separates verified behavior
> from recommended work that is not implemented yet.

## 1. Scope and design rules

django-fusion should provide a coherent server-rendered UI workflow:

- Django Forms and ModelForms own input parsing, validation, normalization,
  errors, and persistence boundaries.
- Django templates own HTML structure and accessible semantics.
- HTMX owns requests, server-rendered fragment updates, and request lifecycle.
- Alpine.js owns small local interactions and presentation state.
- The component registry and the comp template tag remain the reusable rendering
  layer.
- Plugins add optional behavior through explicit extension points; they do not
  replace Django validation, authorization, or ORM.
- Native django-fusion tables must work without django-tables2. The
  django-tables2 adapter remains optional.

Do not add a second form registry, component registry, URL router, or workflow
engine. Compose the existing FormMixin, TableMixin, RoutableComponent, fragment
detection, component registry, and plugin catalog.

## 2. Current implementation map

| Surface | Current implementation | Notes |
|---|---|---|
| Form mixins | fragments/forms/mixins.py | FormMixin, auto-ModelForm, layout metadata, FormTableMixin |
| Field metadata | fragments/forms/tag_generator.py | Converts Django fields to dictionaries; not itself an HTML renderer |
| CRUD forms | fragments/forms/create.py, update.py, delete.py | Django generic views with permission/message hooks |
| Legacy form bases | fragments/forms/forms.py | Imports crispy-forms directly; not exported by forms package __init__ |
| Native table | fragments/tables/mixins.py | TableMixin and RowGenerator |
| ORM row conversion | fragments/tables/row_generator.py | Converts QuerySets / objects / dictionaries to row dictionaries |
| django-tables2 | fragments/tables/table.py | BaseTable and TableView; imports optional package directly |
| Main form templates | templates/components/form/ | form.html, form_field.html, form_block.html, form_simple.html |
| Generic component table | templates/fusion/components/table.html | Explicit rows, CRUD shell, optional django-tables2 branch |
| django-tables2 template | templates/fusion/components/table_tables2.html | Uses render_table |
| HTMX | plugins/htmx/, fragment detection, fusion-js/modules/htmx.ts | Request metadata, response helpers, SSE, client lifecycle |
| Designer | plugins/designer/tools.py | Read-only form/table scaffolds, validation, catalog and preview |

### Important distinction between form templates

1. components/form/form.html renders a normal Django form / BoundField.
2. components/form/form_field.html is currently a Wagtail block-oriented
   renderer. It expects block.value and field_config; it is not a generic
   Django BoundField renderer.
3. components/form/form_block.html is a Wagtail-oriented dynamic form block
   and loads Wagtail template libraries. Keep it in the Wagtail integration
   boundary, not in the minimal Django-only path.
4. fusion/routable_components/forms/form.html is a separate generic
   RoutableComponent form template. Review it against the newer component
   template before either path is retired.

## 3. Recommended end-to-end form lifecycle

The server is the source of truth. The browser can improve feedback, but it
cannot decide whether data is valid or a user is allowed to change a record.

~~~mermaid
flowchart TD
    A[GET form route] --> B[Authorize and build initial data]
    B --> C[Create unbound Django Form]
    C --> D[Render full page or form fragment]
    D --> E[User submits HTML form]
    E --> F[POST / PUT / PATCH handler]
    F --> G[Authenticate and authorize again]
    G --> H[Bind POST and FILES]
    H --> I{Django form is valid?}
    I -- No --> J[Render same bound form with errors]
    J --> K[Full page or HTMX form fragment]
    I -- Yes --> L[Save inside transaction]
    L --> M[Run post-save hooks / on_commit events]
    M --> N[Redirect or return success fragment]
~~~

### Recommended view contract

Use Django's normal form lifecycle where possible. For a custom
RoutableComponent, make the lifecycle explicit rather than assuming that
FormMixin alone behaves like FormView.

A component should provide these responsibilities:

- get_form_class(): explicit form_class, or a safe ModelForm factory.
- get_form_kwargs(): initial values and request-bound data / files.
- get_form(): create one form instance per request lifecycle.
- form_valid(form): persist and return a success response.
- form_invalid(form): preserve the bound form and return validation output.
- get_form_context_data(form): pass the same instance to the template and
  field metadata generator.
- get_success_url(): use a named route or validated same-origin URL.

For a POST request, intended data binding is equivalent to:

~~~python
def get_form_kwargs(self):
    kwargs = dict(self.form_kwargs or {})
    if self.request.method in {"POST", "PUT", "PATCH"}:
        kwargs["data"] = self.request.POST
        kwargs["files"] = self.request.FILES
    return kwargs
~~~

This is a target contract, not a claim that the current FormMixin already does
this. Adapt method handling to the actual component dispatcher and Django
request parsing rules before implementing it.

### Form instance identity

Create the form once and reuse it:

~~~python
def get_form_context_data(self):
    form = self.get_form()
    generator = self.get_form_tag_generator(form=form)
    return {
        "form": form,
        "form_name": self.get_form_name(),
        "fields": generator.get_fields(),
        "layout_groups": generator.get_layout_groups(),
    }
~~~

The current implementation calls get_form() separately for the generator and
for the returned form. Refactor only after tests pin the intended request
lifecycle and subclass override behavior.

## 4. Building a custom Django Form

Prefer an explicit forms.Form or forms.ModelForm for production forms.
Auto-generated ModelForms are convenient scaffolds, not a substitute for an
explicit field allowlist on sensitive models.

~~~python
from django import forms

class ContactForm(forms.Form):
    name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={
            "autocomplete": "name",
            "placeholder": "Full name",
            "data-testid": "contact-name",
        }),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            "autocomplete": "email",
            "inputmode": "email",
        }),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
    )

    def clean_email(self):
        """Normalize the email address before further validation."""
        return self.cleaned_data["email"].strip().lower()
~~~

### Field attributes

Django's Widget.attrs is the canonical place for field-level HTML attributes.
It supports normal HTML attributes and custom attributes such as data-*,
aria-*, hx-*, and x-*.

| Attribute family | Set on | Intended owner |
|---|---|---|
| type, name, required, autocomplete, placeholder | Django widget | Browser / HTML semantics |
| aria-*, id, class | Django widget or field renderer | Accessibility / styling |
| hx-* | Form or widget attrs | HTMX server interaction |
| x-*, @event, :binding | Template or widget attrs | Alpine local behavior |
| data-* | Widget / component props | Stable application hooks |

Do not put authorization, permission decisions, secret tokens, or trusted
business values in client attributes. Never build an attribute string from
untrusted input and mark it safe.

### Layout and field overrides

Current FormMixin exposes form_layout and form_field_kwargs, and
FormTagGenerator can produce ordered field metadata and layout groups.
However, the canonical components/form/form.html currently iterates over the
Django form directly. The guide must not promise that layout_groups
automatically controls that template until the integration is implemented
and tested.

Recommended target behavior:

- preserve Django field order unless an explicit layout is provided;
- validate that every layout field exists;
- render each field exactly once;
- append unassigned fields in their original order;
- preserve hidden fields and formset management fields;
- allow per-field class, label, help text, wrapper, and widget-attribute
  overrides without changing validation semantics.

## 5. HTML form component contract

A reusable form template should expose structured props rather than raw HTML
strings:

| Prop | Meaning |
|---|---|
| form | Bound or unbound Django Form instance |
| form_id | Stable form DOM id |
| form_action | Native browser action URL |
| form_method | Native method, normally POST |
| form_attrs | Validated attribute mapping |
| hx_post / hx_target / hx_swap | HTMX enhancement |
| hx_trigger / hx_sync / hx_indicator | Optional request behavior |
| alpine_data | Named/approved local Alpine component config |
| submit_label | Submit button text |
| show_cancel / cancel_url | Optional cancel action |
| is_multipart | File upload encoding |
| field_layout | Optional layout definition |

### Progressive enhancement rules

- Always render a real method and action for the native HTML form.
- HTMX attributes enhance native submission; they must not be the only
  definition of the form method.
- Include csrf_token inside every internal unsafe-method form.
- For HTMX POST requests, configure the CSRF header once at a trusted common
  ancestor, or rely on the hidden form token where appropriate.
- For file uploads, render enctype="multipart/form-data" and use
  hx-encoding="multipart/form-data" for HTMX submissions.
- Disable or synchronize the submit control during an in-flight mutation.
- Preserve a usable non-JavaScript form submission path.

Example target markup:

~~~django
<form method="post"
      action="{{ form_action }}"
      {% if hx_post %}hx-post="{{ hx_post }}"{% endif %}
      {% if hx_target %}hx-target="{{ hx_target }}"{% endif %}
      {% if hx_swap %}hx-swap="{{ hx_swap }}"{% endif %}
      {% if is_multipart %}enctype="multipart/form-data"{% endif %}
      {% if is_multipart and hx_post %}hx-encoding="multipart/form-data"{% endif %}>
  {% csrf_token %}
  {{ form }}
  <button type="submit"
          {% if hx_post %}hx-disabled-elt="this"{% endif %}>
    {{ submit_label|default:"Save" }}
  </button>
</form>
~~~

For real templates, use the component's escaped prop/attribute mechanism;
this snippet illustrates the contract, not a replacement for the component
renderer.

## 6. HTMX patterns for forms

| Use case | Pattern | Notes |
|---|---|---|
| Load create/edit form | hx-get + stable target | Return a form fragment |
| Submit form | hx-post / hx-put / hx-patch | Bind on server and validate normally |
| Inline field validation | hx-get or hx-post on a field | Debounce and validate only the requested field |
| Dependent select | hx-get on parent select | Return options fragment; validate final value server-side |
| Formset row add/remove | HTMX fragment endpoint | Keep Django management form counts correct |
| Upload | hx-encoding + multipart | Validate size, content, extension and storage policy |
| Duplicate submit prevention | hx-disabled-elt, hx-sync | Server-side idempotency for high-impact writes |
| Success refresh | Response event / OOB swap | Refresh table or related component only after save |

### Response behavior

- Normal browser success: redirect using Post/Redirect/Get.
- Normal browser validation failure: render the bound form with errors.
- HTMX validation failure: return the bound form fragment so default HTMX
  response handling swaps it. If non-2xx validation statuses are introduced,
  configure and test HTMX response handling explicitly.
- HTMX success: return a success fragment or a documented redirect response
  header; do not rely on an accidental 302 swap.
- Permission failure: preserve 403; missing objects preserve 404.
- Invalid method: preserve 405 and the correct Allow header.

## 7. Alpine.js patterns

Alpine should manage local presentation state, not become a second API client.

Good uses:

- show/hide password;
- reveal advanced fields;
- tabs, disclosure panels, and local previews;
- local conditional visibility;
- unsaved-change confirmation;
- focus management and keyboard interactions;
- local state that reacts to HTMX lifecycle events.

Avoid:

- using fetch() for actions already represented by Django endpoints and HTMX;
- duplicating server validation in Alpine as if it were authoritative;
- keeping two unsynchronized copies of the same form value;
- putting large serialized form payloads or secrets in x-data.

Example:

~~~html
<div x-data="{ showPassword: false }">
  <label for="password">Password</label>
  <input id="password" name="password"
         :type="showPassword ? 'text' : 'password'">
  <button type="button" @click="showPassword = !showPassword"
          :aria-pressed="showPassword.toString()">
    Toggle visibility
  </button>
</div>
~~~

For an HTMX form that needs local pending state, prefer HTMX lifecycle events
or a small named Alpine component. Document event names and teardown behavior
so swapped fragments do not accumulate listeners.

## 8. Native TableMixin versus django-tables2

These are two distinct supported approaches.

### Native django-fusion table

Use TableMixin + RowGenerator when the project needs a small server-rendered
table with explicit columns and simple formatters, without adding a dependency.

Current configuration includes:

- table_name
- table_columns
- table_exclude
- table_formatters
- table_headers
- paginate_by
- get_table_data() / get_queryset()

Example:

~~~python
from django_fusion.fragments.tables import TableMixin
from django_fusion.routes.components.routable import RoutableComponent

class ProductList(RoutableComponent, TableMixin):
    table_name = "products"
    table_columns = ["name", "sku", "category__name", "price"]
    table_exclude = ["internal_notes"]
    paginate_by = 25

    def get_queryset(self):
        return (
            Product.objects.filter(is_active=True)
            .select_related("category")
            .order_by("name")
        )
~~~

The current RowGenerator materializes rows into a list. The current
TableMixin pagination context reports counts/page metadata but does not
slice the QuerySet. Do not use this path for large datasets until database-level
pagination is implemented or the consuming view slices the QuerySet itself.

### django-tables2 integration

Install the optional extra:

~~~bash
pip install "django-fusion[tables]"
# or
uv add "django-fusion[tables]"
~~~

Add django_tables2 to INSTALLED_APPS as required by the installed
django-tables2 version and project configuration.

Use a tables.Table subclass for declarative columns, accessors, ordering,
render methods, and table-specific configuration. Use the django-fusion
TableView / table component only after confirming the optional extra is
installed and its template tags are available.

The package template
templates/fusion/components/table_tables2.html loads django_tables2 and calls
render_table. This branch must remain lazy and must not break a base
installation without the extra.

### Choosing between them

| Requirement | Native TableMixin | django-tables2 |
|---|---|---|
| Minimal dependency footprint | Best fit | Optional dependency |
| Small explicit table | Best fit | Works |
| Rich column definitions | Basic | Strong |
| Built-in ordering / pagination | Not complete in current mixin | Provided by integration |
| Custom render methods | Formatters | Column render methods / templates |
| Large QuerySets | Requires DB pagination improvement | Prefer its pagination with optimized QuerySet |
| Styling | Fusion template / custom template | django-tables2 template overrides + Fusion wrapper |

## 9. Table styling and custom rendering

Keep data, column behavior, and presentation separate.

Recommended style layers:

1. Table class: columns, accessors, ordering, visibility, empty value.
2. Column renderer: safe display value or controlled HTML.
3. Template: responsive wrapper, header, body, empty state, pagination.
4. Theme tokens: Bootstrap, Tailwind, or project-owned CSS classes.
5. HTMX behavior: search, sort, pagination, row actions and refresh.
6. Alpine behavior: local column chooser, density toggle, row selection UI.

For django-tables2, override its table templates through the consuming
project's template loader rather than editing the installed dependency.
For the native component, prefer a project override of the documented table
template over changing framework templates.

### Safe cell rendering

The current generic table template has an explicit-rows branch that renders
cells with the safe filter. This is a security-sensitive boundary.
Default cell output should be escaped. Only explicitly trusted renderers should
produce safe HTML, using Django's safe formatting helpers such as format_html().
Never mark user-supplied database content safe.

### QuerySet performance

- Apply authorization and filtering before rendering.
- Use select_related() for single-valued relations.
- Use prefetch_related() for multi-valued relations.
- Apply ordering only from an allowlist of declared columns.
- Slice the QuerySet in the database before materializing rows.
- Use count() only when the pagination UI needs the total.
- Avoid evaluating the same QuerySet separately for rows, headers and counts.
- Prefer explicit column lists over introspecting every model field.
- Do not invoke arbitrary model methods as a column formatter.

## 10. Plugins, attributes and workflows

Use the existing plugin manager/catalog and Designer surface as the extension
boundary. A project-specific form or table plugin should register capabilities
or renderers, not monkey-patch Django classes or mutate global template state.

### Recommended plugin extension points

| Hook | Input | Output |
|---|---|---|
| forms.field_attrs | Form class + field name + request context | Validated widget attributes |
| forms.field_renderer | BoundField + theme | HTML field fragment |
| forms.layout_renderer | Form + layout schema | Ordered field groups |
| forms.validation_response | Bound form + request mode | Full-page or fragment response |
| tables.column_renderer | Column + value + row | Escaped display value |
| tables.queryset | Request + authorized QuerySet | Filtered QuerySet |
| tables.template | Table metadata + render mode | Template selection |
| tables.theme | Component props | CSS class / token mapping |

These hook names are a proposed contract, not current registered hooks. First
check the existing plugin catalog and entry-point lifecycle; do not create a
parallel plugin system.

### Workflow nodes

A form submit workflow should be deterministic and server-owned:

1. parse request;
2. authenticate;
3. authorize action and object;
4. bind form and files;
5. validate;
6. persist inside transaction.atomic();
7. emit side effects with transaction.on_commit();
8. render response / trigger client event.

A table read workflow should be:

1. authorize access;
2. build base QuerySet;
3. apply validated filters;
4. apply allowlisted ordering;
5. paginate at database level;
6. render rows / table;
7. return full page or HTMX fragment.

Workflow node configuration must use registered handlers and validated data.
Never execute arbitrary Python expressions, template source, or JavaScript
supplied by a workflow definition.

## 11. Audit findings and required fixes

The following are findings from the current source reviewed for this guide:

| Priority | Finding | Required action |
|---|---|---|
| P0 | FormMixin.get_form_kwargs() returns static form_kwargs; it does not bind request POST/FILES | Add and test an explicit request-binding contract |
| P0 | get_form_context_data() obtains separate form instances for the generator and form context | Reuse one bound form instance |
| P0 | Generic table template renders explicit cell values with safe | Escape by default; require trusted renderers for safe HTML |
| P1 | TableMixin pagination metadata does not slice the QuerySet | Implement database-level pagination or document external slicing |
| P1 | Table context may call data/queryset generation repeatedly | Resolve data, columns, count and page once per request |
| P1 | FormTagGenerator does not expose the complete widget attrs mapping | Preserve widget attributes and render them through an escaping path |
| P1 | Main form template accepts raw form_extra_attrs safe | Replace raw strings with a validated attribute mapping |
| P1 | Canonical form template iterates form, not layout_groups | Integrate layout groups or narrow the public promise |
| P1 | Wagtail form block templates load Wagtail libraries | Keep them in optional Wagtail integration; test base Django install |
| P1 | fragments/forms/forms.py imports crispy-forms, absent from current project extras | Remove/replace unused legacy module or declare a guarded optional integration |
| P1 | TableView imports django_tables2 at module import time | Keep imports lazy and test import behavior without the tables extra |
| P2 | Existing form/table docs describe inconsistent template paths and behavior | Reconcile DF-006 and auxiliary guides with source and tests |
| P2 | Designer scaffolds expose only a small subset of field/column styling and behavior | Expand schemas only after the runtime contract is stable |

P0 items should be resolved before advertising Custom Forms as a complete
request-to-persistence framework.

## 12. Designer generation guide

The current Designer provides review-only tools:

- designer.form_scaffold
- designer.table_scaffold
- designer.validate
- designer.preview
- designer.component_catalog

Generated code is a draft; it is not written to project files. Keep this
safety boundary.

Recommended generation inputs:

### Form scaffold

- form class name and base class;
- Django Form vs ModelForm;
- explicit model field allowlist;
- field type, label, help text, required, validators and widget;
- field layout and responsive columns;
- HTML attributes (aria-*, data-*, hx-*, x-*);
- style preset and per-field class overrides;
- request method, success behavior and response mode;
- plugin hooks required by the form.

### Table scaffold

- table class and model / QuerySet source;
- explicit columns, accessors, labels and ordering allowlist;
- renderers and safe HTML policy;
- filters, search and pagination;
- row actions and permission requirements;
- style preset and responsive behavior;
- native TableMixin vs django-tables2 backend;
- HTMX target and fragment response contract.

Validation should verify schema shape, allowed field/column names, duplicate
fields, missing layout references, unsafe attribute names, unsupported plugin
hooks, and optional dependency availability. Preview only registered components
with sanitized representative data.

## 13. Documentation and implementation plan

| Phase | Work | Deliverable | Exit criteria |
|---|---|---|---|
| 0. Audit | Map views, templates, mixins, plugins, tests and optional imports | Form/table inventory | Every public entry point has an owner and tested import path |
| 1. Correctness | Bind POST/FILES, reuse form instance, fix response lifecycle and escaping | Stable form contract | GET/POST/invalid/success/file tests pass |
| 2. Attributes | Define structured HTML attrs and widget-level HTMX/Alpine metadata | Attribute contract | Safe rendering and round-trip tests pass |
| 3. Layout | Connect FormTagGenerator groups to canonical form template | Layout renderer | Fields render once and errors remain attached |
| 4. Tables | Add DB pagination, filtering, sorting allowlist and one-pass context | Native table contract | Query-count and large-queryset tests pass |
| 5. Optional adapters | Lazy django-tables2 and Wagtail integrations | Extras + adapter docs | Django-only import and install tests pass |
| 6. Plugins/workflows | Register field/column renderers and workflow nodes | Extension API | Plugins can extend without monkey-patching |
| 7. Designer | Expand scaffold/validate/preview schemas | Generation guide | Generated examples validate and remain review-only |
| 8. Documentation QA | Reconcile DF-006, component case studies, quickstart and support matrix | Updated docs index | All examples execute in CI |

### Recommended sequence

Implement phases 0–4 before expanding Designer generation. Otherwise the
Designer will generate code against unstable or misleading contracts.

## 14. Required test matrix

- Form GET: initial values, hidden fields, widget attrs and permissions.
- Form POST valid: cleaned data, persistence, redirect/fragment response.
- Form POST invalid: same bound instance, field errors and non-field errors.
- Multipart upload: native and HTMX encoding, file validation and storage.
- Formset: management fields, add/delete row, prefix isolation.
- HTMX: target, swap, CSRF, duplicate submit, error response and history.
- Alpine: local state only, focus/keyboard, swapped fragment lifecycle.
- Attributes: escaped values, rejected event-handler attrs, aria-*, data-*,
  hx-*, x-*.
- Native table: empty data, explicit columns, related columns, formatters,
  pagination, ordering allowlist and query counts.
- django-tables2: extra installed, extra absent, template override and rendering.
- Wagtail: block renderer works when Wagtail is installed; base Django install
  does not import Wagtail tags.
- Designer: schema validation, no file writes, no arbitrary code execution.
- Workflow: order, disabled nodes, permission failures, rollback and on-commit
  side effects.

## 15. Related documentation

- DF-006 Forms & Tables (06-forms-and-tables.md)
- Component case studies (COMPONENT_CASE_STUDIES.md)
- Component forms & tables notes (COMPONENT_FORMS_TABLES.md)
- HTMX + Alpine + workflows blueprint (25-htmx-alpine-workflows-erd.md)
- Designer MCP guide (DESIGNER_MCP.md)
- Django Forms: https://docs.djangoproject.com/en/6.0/topics/forms/
- Django form rendering API: https://docs.djangoproject.com/en/6.0/ref/forms/renderers/
- django-htmx CSRF and partial rendering tips: https://django-htmx.readthedocs.io/en/latest/tips.html


## Cross-blueprint governance

This guide is tracked as BP-003, BP-005, BP-006, BP-007, BP-010 and BP-012 in the [central Blueprint Registry](BLUEPRINTS.md). The unified view/action integration contract is described in [DF-033](33-view-architecture-and-viewsets-blueprint.md). Stabilize request/response and field/table contracts before expanding Designer generation.


## 12. Expanded HTML I/O contract and implementation plan

This section defines the complete HTML input/output path for forms, tables, actions and fragments. It is a target implementation plan; the current implementation map in Section 2 remains the source for what exists today.

### 12.1 HTML input contract

The browser sends an HTTP request. It does not send a trusted Python action, permission decision or model update.

| Input source | Django reader | Rules |
|---|---|---|
| URL path and query | URL resolver and `request.GET` | Route parameters are resolved by Django; query keys are validated against declared filters |
| Native form fields | `request.POST` | Bind only declared Django Form fields; reject or explicitly ignore unknown keys by policy |
| File controls | `request.FILES` | Enforce size, count, content validation and storage policy |
| JSON body | Bounded JSON parser for declared JSON endpoints | Require expected content type, valid encoding and body-size limit |
| Headers | `request.headers` | Read only documented headers; never trust client-supplied identity/permission headers |
| HTMX metadata | `request.htmx` / the project's existing HTMX adapter | Use only to select response presentation; never as authorization |
| Alpine state | Submitted native fields or explicit action payload | Treat as untrusted input; server validation remains authoritative |
| Action identity | Resolved Django route + registered ActionSpec | A hidden action ID or data attribute alone cannot dispatch or authorize |

Input processing sequence:

1. Resolve the URL and allowed HTTP method through Django.
2. Apply middleware authentication, session and CSRF checks.
3. Resolve the registered action/view contract.
4. Check action-level and object-level permissions.
5. Parse the declared content type with bounded body/file limits.
6. Bind one form/serializer instance and validate.
7. Pass only cleaned/validated data to the service or workflow.
8. Apply transaction and idempotency policy for mutations.
9. Render the declared response variant.

### 12.2 HTML output contract

| Output | Required behavior |
|---|---|
| Full document | Semantic HTML, page layout, title/meta, accessible landmarks and normal navigation |
| Fragment | Stable `fragment_name`, predictable root element/ID and no duplicated page shell |
| Form fragment | Same bound form instance, field errors, non-field errors, CSRF and management fields |
| Table fragment | Stable row/action IDs, empty/loading/error states and bounded page results |
| Validation response | Preserve entered values and expose accessible field-level error references |
| Redirect | Use Post/Redirect/Get for normal browser navigation; explicit HTMX redirect semantics |
| JSON | Declared content type and stable error envelope; never accidentally return HTML |
| File/download | Safe content disposition, validated filename, streaming/close behavior |
| SSE/stream | Explicit lifecycle, cancellation, heartbeat and disconnect behavior |

Rendering requirements:
- Escape text, attribute values and user-controlled URLs by default.
- Use a single validated attribute renderer for native HTML, ARIA, data, HTMX and approved Alpine attributes.
- Keep raw HTML opt-in, narrowly scoped and covered by security tests.
- Set response status, content type, charset, cache policy and security headers deliberately.
- Keep HTMX response headers and Unpoly metadata behind their adapters.
- Do not return a full page where a fragment is declared, or a fragment where a full page is required.
- Do not emit success events until the transaction has committed.
- Close iterators and file handles on normal completion, exceptions and client disconnect.

### 12.3 HTML attribute enhancement pipeline

The attribute renderer should accept structured metadata rather than arbitrary concatenated strings.

| Attribute namespace | Examples | Owner | Validation |
|---|---|---|---|
| Native HTML | `method`, `action`, `name`, `type`, `autocomplete`, `enctype` | Django widget/template | Valid HTML values and form semantics |
| Accessibility | `aria-label`, `aria-describedby`, `aria-invalid`, `role` | Field/component renderer | Valid references and accessible state |
| Stable hooks | `data-testid`, `data-fusion-action`, `data-view` | Framework/application metadata | Non-secret identifiers only |
| HTMX | `hx-post`, `hx-get`, `hx-target`, `hx-swap`, `hx-sync`, `hx-include` | Registered server action | Route/method/target allowlists |
| Alpine | `x-data`, `x-model`, `x-show`, `x-bind`, `x-on`, `x-transition` | Local UI component | Pinned directive set and trusted expressions |

Requirements:
- Preserve Django `Widget.attrs` compatibility for existing users.
- Normalize names and values at render time and reject conflicting duplicate declarations.
- Distinguish literal strings, JSON state, route references and trusted registered expressions.
- Never interpolate user-controlled values into Alpine expressions or mark assembled attributes safe.
- Do not place credentials, CSRF tokens, permissions, model dumps or sensitive form payloads in attributes.
- Plugins may add a registered attribute policy/renderer but cannot disable escaping or widen trust implicitly.
- Inventory unknown/dynamic attributes and require explicit allowlisting.

### 12.4 Action sender and server reader

The form/template is the action sender. Django's URL resolver and registered action contract are the reader.

**Sender requirements**
- Keep native `method` and `action` attributes even when HTMX is enabled.
- Use a real submit button and named submit intent for action forms.
- Add HTMX attributes only as progressive enhancement of the same Django route.
- Include CSRF for unsafe methods; never place tokens in URLs or Alpine/data attributes.
- Send only the fields declared by the form/action schema.
- Use stable action IDs for diagnostics, not as a security boundary.
- Disable/synchronize submit controls during requests, and use idempotency protection for high-impact writes.

**Reader requirements**
- Resolve the request through Django URL routing; never dispatch solely from a posted action ID.
- Match resolved route, HTTP method and registered ActionSpec.
- Authenticate and re-check object permissions for every mutation.
- Parse `POST`/`FILES` for forms and bounded JSON only for declared JSON endpoints.
- Validate through Django Forms/ModelForms or the declared serializer/schema.
- Execute the same handler/service/workflow for normal HTML and HTMX requests.
- Negotiate only the response renderer based on request context; do not change business behavior.
- Preserve 400, 403, 404, 405, 409 and 415 semantics where applicable.

### 12.5 Form and table I/O lifecycle

~~~mermaid
flowchart TD
  A[Native HTML form or table action] --> B[Django URL resolver]
  B --> C[Authentication and CSRF]
  C --> D[Action and object permission]
  D --> E[Bounded POST FILES or JSON parsing]
  E --> F[Django Form / schema validation]
  F --> G{Valid?}
  G -- No --> H[Render bound form errors]
  G -- Yes --> I[Service / transaction]
  I --> J[Commit and post-commit events]
  J --> K[Typed response contract]
  K --> L[Full HTML / fragment / JSON / redirect / stream]
~~~

### 12.6 Required I/O test matrix

- Native form submission works without HTMX/Alpine.
- HTMX and normal browser submissions execute the same server action.
- GET/HEAD remain safe; unsafe methods require CSRF.
- Bound forms preserve values and field/non-field errors on validation failure.
- Multipart upload validates size, count, content and storage rules.
- JSON endpoints reject malformed JSON, wrong content types and oversized bodies.
- Unknown fields, invalid ordering, unsafe redirects and unregistered actions are rejected.
- HTML and attributes are escaped; only reviewed safe markup bypasses escaping.
- Full page, fragment, OOB update and redirect behaviors are explicit.
- Permission, missing-object, conflict and unsupported-method statuses remain correct.
- Alpine state is reinitialized/cleaned up after fragment replacement without duplicate listeners.
- Table pagination stays in the database and large outputs remain bounded.
- Streaming/file responses close resources on completion, failure and disconnect.

### 12.7 Delivery phases

| Phase | Work | Acceptance |
|---|---|---|
| HIO-0 | Inventory current templates, widget attrs, HTMX/Alpine usage and response modes | Generated inventory plus gap report |
| HIO-1 | Define structured attribute metadata and safe renderer | Escaping, conflict and allowlist tests |
| HIO-2 | Standardize sender ActionSpec and Django reader/resolver contract | Same action works for normal and HTMX requests |
| HIO-3 | Complete form binding, errors, formsets and upload handling | Full/fragment parity and bounded parsing |
| HIO-4 | Complete table HTML, filters, pagination and row actions | DB pagination, stable IDs and permission tests |
| HIO-5 | Complete output variants, redirects, OOB, JSON, files and streams | Response contract/conformance suite |
| HIO-6 | Harden accessibility, security and lifecycle behavior | Security, keyboard, screen-reader and fragment lifecycle tests |
