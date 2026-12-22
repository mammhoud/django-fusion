"""Recipe: load-more button with busy state and URL push."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.loadmore",
        title="Load more with busy state",
        capabilities=("load-more", "htmx"),
        why="Append the next page on click while showing a busy indicator and pushing history.",
        server="FragmentView paginated by ?page=; return only the new rows fragment.",
        client='hx-post="/items/?page=2" hx-indicator="#load-more-busy" hx-push-url="true"',
        template='{% hx_post "/items/?page=2" indicator="#load-more-busy" %}',
        url='path("items/", ItemListView.as_view())  # paginated fragment road',
        checks=[
            "'hx-indicator' in fusion.htmx.post('/items/?page=2').indicator('#load-more-busy').attrs",
            "'hx-push-url' in fusion.htmx.post('/items/?page=2').push_url('true').attrs",
        ],
        pitfalls=("Server must append (afterend), not replace, or earlier pages disappear.",),
    ),
]
