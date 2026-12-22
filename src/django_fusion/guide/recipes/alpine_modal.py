"""Recipe: modal with Alpine state and focus management."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.modal",
        title="Modal with Alpine state and focus",
        capabilities=("modal", "alpine"),
        why="Own the open/close state client-side; the server only supplies the modal fragment.",
        server="Render the modal shell fragment on demand (see htmx.modal).",
        client='x-data="{open: false}" with @click toggles; trap focus while open.',
        template='{% x_data open=False %}<button {% x_on "click" "open = !open" %}>Open</button>',
        checks=["'x-data' in fusion.alpine.data({'open': False}).attrs"],
        pitfalls=("Return focus to the trigger on close; Esc must close and trap focus while open.",),
    ),
]
