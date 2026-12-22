"""Recipe: drag-to-reorder rows."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.reorder",
        title="Drag-to-reorder rows",
        capabilities=("drag", "reorder", "htmx", "alpine"),
        why="Reorder lists by dragging; the server persists the new order in one request.",
        server="PUT endpoint receives the ordered id list and rewrites order fields transactionally.",
        client="Pointer events move the row; on drop, send the new order with hx-put.",
        template='{% hx_put "/items/reorder/" include="#ordered-ids" %}',
        url='path("items/reorder/", ItemReorderView.as_view())',
        checks=[
            "'hx-put' in fusion.htmx.put('/items/reorder/').attrs",
            "'hx-include' in fusion.htmx.put('/items/reorder/').include('#ordered-ids').attrs",
        ],
        pitfalls=("Send the full ordered id list, not deltas — concurrent reorders must not corrupt order fields.",),
    ),
]
