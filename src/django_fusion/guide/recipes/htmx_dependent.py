"""Recipe: dependent selects with a filtered-options fragment."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.dependent",
        title="Dependent selects with filtered fragment",
        capabilities=("dependent", "forms", "alpine"),
        why="Child options depend on the parent selection without shipping the whole dataset.",
        server="Options endpoint filters by the parent value and returns the <option> fragment.",
        client='hx-get="/forms/fields/" hx-include="#country" hx-trigger="change" hx-target="#city"',
        template='{% hx_get "/forms/fields/" include="#country" target="#city" %}',
        url='path("forms/fields/", FieldOptionsView.as_view())',
        checks=[
            "'hx-include' in fusion.htmx.get('/forms/fields/').include('#country').attrs",
            "'hx-trigger' in fusion.htmx.get('/forms/fields/').trigger('change').attrs",
        ],
        pitfalls=("Clear the child select when the parent changes, or stale options remain selected.",),
    ),
]
