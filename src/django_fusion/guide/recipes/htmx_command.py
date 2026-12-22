"""Recipe: command palette over a search endpoint."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.command",
        title="Command palette over a search endpoint",
        capabilities=("command", "search", "alpine"),
        why="Keyboard-first navigation without shipping a client-side route table.",
        server="Search endpoint returns action fragments (title + target) for the palette list.",
        client='hx-get="/search/" hx-trigger="keyup changed delay:200ms" hx-target="#palette-results"',
        template='{% hx_get "/search/" trigger="keyup changed delay:200ms" target="#palette-results" %}',
        url='path("search/", CommandSearchView.as_view())',
        checks=["'hx-trigger' in fusion.htmx.get('/search/').trigger('keyup changed delay:200ms').attrs"],
        pitfalls=("Debounce the keystrokes; one request per key hammers the search endpoint.",),
    ),
]
