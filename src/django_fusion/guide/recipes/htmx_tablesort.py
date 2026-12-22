"""Recipe: table sort/filter driven by viewset parameters."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.tablesort",
        title="Table sort/filter via viewset params",
        capabilities=("table", "htmx", "alpine"),
        why="Sort and filter server-side so large tables stay fragments, not client datasets.",
        server="ModelViewset exposes ordering/filter params; the table is a fragment road.",
        client='hx-get="/items/" hx-include="#sort-form" hx-target="#table" hx-trigger="click"',
        template='{% hx_get "/items/" include="#sort-form" target="#table" %}',
        url='path("items/", ItemViewset.as_view({"get": "list"}))',
        checks=["'hx-include' in fusion.htmx.get('/items/').include('#sort-form').attrs"],
        pitfalls=("Persist the active sort in the URL so the view stays shareable.",),
    ),
]
