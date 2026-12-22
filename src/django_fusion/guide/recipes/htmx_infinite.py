"""Recipe: infinite scroll with a sentinel and fragment pages."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.infinite",
        title="Infinite scroll with a sentinel trigger",
        capabilities=("infinite", "htmx", "alpine"),
        why="Load the next page when a sentinel scrolls into view — no SPA router needed.",
        server="FragmentView paginated by ?page=; render the sentinel row inside the fragment.",
        client='hx-get="/items/?page=2" hx-trigger="revealed" hx-swap="afterend"',
        template='{% hx_get "/items/?page=2" trigger="revealed" swap="afterend" %}',
        url='path("items/", ItemListView.as_view())  # paginated fragment road',
        checks=[
            "'hx-trigger' in fusion.htmx.get('/items/?page=2').trigger('revealed').attrs",
            "'hx-get' in fusion.htmx.get('/items/?page=2').attrs",
        ],
        pitfalls=("Re-observe the sentinel after every swap; the old node is replaced.",),
    ),
]
