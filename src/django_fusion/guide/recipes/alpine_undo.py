"""Recipe: undo state for soft-deleted rows."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.undo",
        title="Undo state",
        capabilities=("undo", "alpine"),
        why="Offer an undo window after a destructive action instead of a scary confirm dialog.",
        server="Soft-delete the row and return a token; a restore endpoint accepts the token.",
        client='x-data="{lastDeleted: null}" — toast carries the undo action (see htmx.toasts).',
        template='{% x_data lastDeleted="null" %}...{% x_on "click" "restore(lastDeleted)" %}',
        checks=["'x-data' in fusion.alpine.data({'lastDeleted': None}).attrs"],
        pitfalls=("Undo must be idempotent server-side; the token may be replayed after expiry.",),
    ),
]
