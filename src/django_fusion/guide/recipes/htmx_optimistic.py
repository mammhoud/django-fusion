"""Recipe: optimistic toggle with rollback on error."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.optimistic",
        title="Optimistic toggle with rollback",
        capabilities=("optimistic", "alpine", "htmx"),
        why="Apply the change immediately, reconcile with the server, roll back on failure.",
        server="Return 202 with the reconciled row; return 4xx on rejection so the client rolls back.",
        client='hx-post="/items/1/toggle" hx-swap="outerHTML" — Alpine keeps the pre-toggle state for rollback.',
        template='{% hx_post "/items/1/toggle" swap="outerHTML" %}',
        url='path("items/<uuid:pk>/toggle/", ItemToggleView.as_view())',
        checks=["'hx-swap' in fusion.htmx.post('/items/1/toggle/').swap('outerHTML').attrs"],
        pitfalls=("Store the previous value before the request; without it there is nothing to roll back to.",),
    ),
]
