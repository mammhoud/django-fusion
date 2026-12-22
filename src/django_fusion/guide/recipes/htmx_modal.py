from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.modal",
        title="Modal rendered into a target",
        capabilities=("modal", "htmx", "alpine"),
        why="Render modal content on demand without a SPA router.",
        server="Return a fragment that contains the modal shell.",
        client='hx-get="/items/1/edit" hx-target="#modal-root" hx-swap="innerHTML"',
        template='{% hx_get "/items/1/edit" target="#modal-root" swap="innerHTML" %}',
        checks=["'hx-target' in fusion.htmx.get('/items/1/edit').target('#modal-root').attrs"],
        pitfalls=("Reset focus when the modal opens/closes.",),
    ),
]
