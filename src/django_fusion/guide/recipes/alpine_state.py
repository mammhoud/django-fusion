from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="alpine.state",
        title="Local Alpine state",
        capabilities=("alpine", "state"),
        why="Keep ephemeral UI state on the client.",
        server="Render initial state in x-data or data attributes.",
        client='x-data="{open: false}"',
        template='<div {% x_data open=False %}>...content...</div>',
        checks=["'x-data' in fusion.alpine.data({'open': False}).attrs"],
        pitfalls=("Do not duplicate server truth in Alpine state.",),
    ),
]
