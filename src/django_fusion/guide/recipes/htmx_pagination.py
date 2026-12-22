from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.pagination",
        title="Pagination via fragment responses",
        capabilities=("pagination", "htmx"),
        why="Keep pagination server-rendered and URL-shareable.",
        server="Render the page fragment; return HX-Push-Url for the new page.",
        client='hx-get="/items/?page=2" hx-target="#items" hx-swap="innerHTML"',
        template='{% hx_get "/items/?page=2" target="#items" swap="innerHTML" %}',
        checks=["'hx-get' in fusion.htmx.get('/items/?page=2').attrs"],
        pitfalls=("Preserve filters in the query string.",),
    ),
]
