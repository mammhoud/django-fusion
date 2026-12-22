"""Recipe: skeleton loading state."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.skeleton",
        title="Skeleton loading state",
        capabilities=("skeleton", "htmx"),
        why="Show a skeleton while the fragment loads instead of a blank target or spinner.",
        server="Render the skeleton markup as the initial fragment content (config/skeleton.py).",
        client='hx-indicator="#skeleton" — the indicator shows while the request is in flight.',
        template='{% hx_get "/items/" indicator="#skeleton" %}<div id="skeleton" class="fusion-skeleton">...</div>',
        checks=["'hx-indicator' in fusion.htmx.get('/items/').indicator('#skeleton').attrs"],
        pitfalls=("Hide the skeleton on both success and error (hx-on::after-request), or it sticks forever.",),
    ),
]
