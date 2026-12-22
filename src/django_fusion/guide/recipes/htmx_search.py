"""Recipe: debounced search with a fragment response."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.search",
        title="Debounced search with a fragment response",
        capabilities=("search", "htmx", "alpine"),
        why="Search feels instant without a SPA and keeps the URL shareable.",
        server="class ItemSearchView(FragmentView): route 'items/search/'",
        client="hx-get=\"/items/search\" hx-target=\"#results\" hx-trigger=\"input changed delay:300ms\"",
        template="{% hx_get \"/items/search\" target=\"#results\" swap=\"innerHTML\" %}",
        url="path(\"items/search/\", ItemSearchView.as_view())",
        checks=["'hx-get' in fusion.htmx.get('/items/search').attrs"],
        pitfalls=("Empty query returns 200 with an empty state, not 404.",),
    ),
]
