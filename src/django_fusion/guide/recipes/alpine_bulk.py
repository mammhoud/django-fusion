"""Recipe: bulk selection state."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.bulk",
        title="Bulk selection state",
        capabilities=("bulk", "alpine"),
        why="Track which rows are selected client-side; send the id list with one bulk request.",
        server="Bulk endpoint receives the id list (see htmx.bulk) and validates every id.",
        client='x-data="{selected: []}" toggled per row; header checkbox selects all visible.',
        template='{% x_data selected="" %}<input type="checkbox" {% x_on "change" "toggle($event.target.value)" %}>',
        checks=["'x-data' in fusion.alpine.data({'selected': []}).attrs"],
        pitfalls=("Reset the selection after a successful bulk action or after a swap replaces the rows.",),
    ),
]
