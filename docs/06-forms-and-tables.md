# Forms & Tables — DF-006

> This page is the short API map. The canonical implementation and extension
> guide is [DF-032: Custom Forms, Tables, HTMX & Alpine.js](32-custom-forms-and-tables.md).
> DF-032 distinguishes verified current behavior from proposed improvements.

## Public entry points

~~~python
from django_fusion.fragments.forms import FormMixin, FormTableMixin, FormTagGenerator
from django_fusion.fragments.tables import TableMixin, RowGenerator
~~~

The main implementation files are:

- Forms: src/django_fusion/fragments/forms/mixins.py
- Field metadata: src/django_fusion/fragments/forms/tag_generator.py
- CRUD views: src/django_fusion/fragments/forms/create.py,
  update.py, and delete.py
- Native tables: src/django_fusion/fragments/tables/mixins.py
  and row_generator.py
- django-tables2 adapter: src/django_fusion/fragments/tables/table.py
- Form templates: src/django_fusion/templates/components/form/
- Table component: src/django_fusion/templates/fusion/components/table.html

## FormMixin

FormMixin supports:

- form_name and form_class;
- ModelForm generation from a model when form_class is omitted;
- form_layout and form_field_kwargs metadata;
- FormTagGenerator field metadata and layout groups;
- FormTableMixin for combined form and table context.

Current caveats:

- get_form_kwargs() currently returns the configured form_kwargs mapping; it
  does not bind request.POST or request.FILES by itself.
- get_form_context_data() currently creates separate form instances for the
  generator and returned form context. Do not assume those are the same bound
  instance.
- The canonical form template currently iterates over form directly; layout
  metadata is not automatically proof that the template applies form_layout.
- Use Django's standard FormView / CreateView / UpdateView lifecycle or provide
  an explicit request-binding and validation lifecycle in custom components.

## TableMixin

TableMixin supports:

- table_name, table_headers, table_data;
- table_columns, table_exclude, table_formatters;
- RowGenerator conversion from QuerySets, model instances and dictionaries;
- get_table_data(), get_table_headers(), and get_table_context_data().

Current caveats:

- paginate_by currently contributes pagination metadata; it does not itself
  slice the QuerySet before RowGenerator materializes rows.
- Table context generation can request data more than once. Large QuerySets
  need database-level pagination and one-pass context construction.
- Native TableMixin does not provide complete built-in sorting/filtering.

## django-tables2

django-tables2 is optional and is installed with:

~~~bash
pip install "django-fusion[tables]"
~~~

The django-tables2 adapter is separate from native TableMixin. Its module imports
django-tables2 directly, so optional-import behavior must be verified before
importing that adapter in a base installation.

## Templates and component rendering

The current FormMixin template lookup is:

1. components/form/<form_name>.html
2. components/form/form.html

The current TableMixin lookup is:

1. plugins/tables/<table_name>.html
2. components/table.html

These are the exact lists returned by the current mixin methods. Actual
resolution still depends on the consuming project's Django template loaders
and registered include paths.

The component renderer also provides
templates/fusion/components/table.html, with explicit-row, CRUD-shell, and
optional django-tables2 rendering branches. Do not confuse this component
template with the routable-component table template.

## Security and performance

- Keep validation and authorization on the server.
- Keep CSRF protection enabled for every unsafe request.
- Escape user-controlled table cell content. Trusted HTML must be explicit.
- Use select_related() and prefetch_related() for relation columns.
- Apply filters, ordering allowlists, and pagination before row materialization.
- Keep Wagtail-specific form block templates behind the Wagtail integration.

See [DF-032](32-custom-forms-and-tables.md) for complete form lifecycle,
HTMX/Alpine attributes, widget customization, table styling, plugins, workflow
nodes, Designer scaffolding, audit findings, and the implementation/test plan.
