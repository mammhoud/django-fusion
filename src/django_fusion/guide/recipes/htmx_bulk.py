"""Recipe: bulk action over a POST of selected ids."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.bulk",
        title="Bulk action over a POST of ids",
        capabilities=("bulk", "htmx", "alpine"),
        why="One request for many rows keeps bulk work auditable and cancellable.",
        server="Viewset action accepts an `ids` list; confirm on the client before sending.",
        client='hx-post="/items/bulk/" hx-confirm="Apply to the selected items?" hx-include="#selection"',
        template='{% hx_post "/items/bulk/" confirm="Apply to the selected items?" %}',
        url='path("items/bulk/", ItemBulkActionView.as_view())',
        checks=[
            "'hx-confirm' in fusion.htmx.post('/items/bulk/').confirm('Apply to the selected items?').attrs",
            "'hx-post' in fusion.htmx.post('/items/bulk/').attrs",
        ],
        pitfalls=("Validate every id server-side; the selection set is user-controlled input.",),
    ),
]
