"""Recipe: export a dataset as a download response."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.export",
        title="Export as a download response",
        capabilities=("export", "htmx"),
        why="Stream CSV/XLSX straight from the view instead of buffering it in the browser.",
        server="StreamingHttpResponse with Content-Disposition: attachment.",
        client='hx-get="/items/export.csv" hx-indicator="#export-busy"',
        template='{% hx_get "/items/export.csv" indicator="#export-busy" %}',
        url='path("items/export.csv/", ItemExportView.as_view())',
        checks=[
            "'hx-get' in fusion.htmx.get('/items/export.csv').attrs",
            "'hx-indicator' in fusion.htmx.get('/items/export.csv').indicator('#export-busy').attrs",
        ],
        pitfalls=("Do not swap a download response into the DOM; let the browser handle it.",),
    ),
]
