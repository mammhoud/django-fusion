"""Recipe: permission gating of rows and actions."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.permissions",
        title="Permission gating",
        capabilities=("permissions", "htmx"),
        why="Hide or disable what the user may not do — and enforce it server-side regardless.",
        server="Return a 403 fragment for forbidden actions; render gated UI from the same permission check.",
        client="Disable/gate controls client-side for UX; the server check is the real boundary.",
        template='{% hx_post "/items/1/delete/" %} with hx-confirm — 403 fragment swaps in an error state',
        checks=["True"],
        pitfalls=("Client-side hiding is cosmetic; every gated endpoint re-checks permissions.",),
    ),
]
