from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.confirm",
        title="Confirm before destructive actions",
        capabilities=("confirm", "htmx"),
        why="Prevent accidental destructive requests.",
        server="POST/DELETE handler returns a fragment or redirect.",
        client='hx-post="/items/1/delete" hx-confirm="Delete this?"',
        template='{% hx_post "/items/1/delete" confirm="Delete this?" target="#item-1" swap="outerHTML" %}',
        checks=["'hx-confirm' in fusion.htmx.post('/items/1/delete').confirm('Delete this?').attrs"],
        pitfalls=("Also enforce permission checks server-side.",),
    ),
]
