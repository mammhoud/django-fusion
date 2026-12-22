"""Recipe: inline edit via a PATCH/PUT fragment."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.inline",
        title="Inline edit via PATCH fragment",
        capabilities=("inline", "htmx", "alpine"),
        why="Edit a cell in place; the server returns the updated row fragment.",
        server="PUT/PATCH endpoint validates the field and returns the re-rendered row.",
        client='hx-put="/items/1/" hx-swap="outerHTML" hx-target="#row-1"',
        template='{% hx_put "/items/1/" swap="outerHTML" target="#row-1" %}',
        url='path("items/<uuid:pk>/", ItemDetailView.as_view())',
        checks=[
            "'hx-put' in fusion.htmx.put('/items/1/').attrs",
            "'hx-swap' in fusion.htmx.put('/items/1/').swap('outerHTML').attrs",
        ],
        pitfalls=("Return field errors as a fragment (422), not a redirect, or the row loses its error state.",),
    ),
]
