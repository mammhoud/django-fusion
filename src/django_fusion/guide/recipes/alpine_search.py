"""Recipe: client-side search state."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.search",
        title="Client-side search state",
        capabilities=("search", "alpine"),
        why="Filter an already-loaded list instantly without a round trip.",
        server="Ship the full dataset only when it is small and public.",
        client='x-data="{q: \'\'}" with x-on:input.debounce and x-show filters.',
        template='{% x_data q="" %}<input {% x_on "input" "q = $event.target.value" %}>',
        checks=["'x-on:input' in fusion.alpine.data({'q': ''}).on('input', 'q = $event.target.value').attrs"],
        pitfalls=("Client filtering is for loaded data only — paginate server-side for large sets.",),
    ),
]
