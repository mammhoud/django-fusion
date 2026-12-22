"""Recipe: empty-state rendering with Alpine reveal."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.empty",
        title="Empty state rendering",
        capabilities=("empty", "alpine"),
        why="Reveal a designed empty state when client-side filters or loads produce no results.",
        server="Render the empty-state block server-side too (see htmx.empty) for the no-JS road.",
        client='x-data="{items: []}" with x-show="items.length === 0" on the empty block.',
        template='{% x_data items="" %}<div {% x_show "items.length === 0" %}>Nothing here yet</div>',
        checks=["'x-data' in fusion.alpine.data({'items': []}).attrs"],
        pitfalls=("Keep server and client empty states visually identical or the UI flickers on swap.",),
    ),
]
