"""Recipe: hx-vals sync from Alpine state."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="interactive.vals",
        title="hx-vals sync from Alpine state",
        capabilities=("interactive", "htmx", "alpine"),
        why="Send client-side state (filters, page, sort) with every request without manual URL building.",
        server="Endpoints read the extra params from the query/body like any other input.",
        client='hx-vals="{\"page\": page}" kept in sync by the bridge from x-data.',
        template='{% hx_get "/items/" %} with hx-vals bound to Alpine state',
        checks=[
            "'hx-vals' in fusion.htmx.get('/items/').option('hx-vals', {'page': 2}).attrs",
            "'x-data' in fusion.alpine.data({'page': 1}).attrs",
        ],
        pitfalls=("hx-vals is evaluated per request — keep the Alpine expression cheap and side-effect free.",),
    ),
]
