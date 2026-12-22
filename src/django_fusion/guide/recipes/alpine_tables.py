"""Recipe: table row state via x-data."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.tables",
        title="Table row state via x-data",
        capabilities=("tables", "alpine"),
        why="Row expansion, selection, and column visibility are ephemeral UI state — Alpine owns them.",
        server="Rows are fragments; the server re-renders on sort/filter (see htmx.tablesort).",
        client='x-data="{expanded: null, selected: []}" per table scope.',
        template='{% x_data expanded="null" %}<tbody>...rows...</tbody>',
        checks=["'x-data' in fusion.alpine.data({'expanded': None, 'selected': []}).attrs"],
        pitfalls=("Scope x-data per table; a page-level scope leaks state between tables.",),
    ),
]
