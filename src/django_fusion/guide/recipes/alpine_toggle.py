"""Recipe: Alpine toggle with bridge re-initialization."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.toggle",
        title="Alpine toggle that survives HTMX swaps",
        capabilities=("alpine", "htmx"),
        why="Alpine owns the toggle state; the bridge re-initialises it after swaps.",
        server="{% x_data open=False %}<button {% x_on \"click\" \"open = !open\" %}>",
        client="x-data=\"{open: false}\" @click=\"open = !open\"",
        template='<div {% x_data open=False %}><button {% x_on "click" "open = !open" %}>Toggle</button></div>',
        checks=["'x-data' in fusion.alpine.data({'open': False}).attrs"],
        pitfalls=("State is lost if the Alpine bridge is not loaded.",),
    ),
]
