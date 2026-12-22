"""Recipe: using the component registry."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="comp.usage",
        title="Component registry usage",
        capabilities=("comp", "components"),
        why="{% comp %} resolves names through the process-global registry; know where it lives.",
        server="from django_fusion.comp._init import components — register paths via registry.register_include_paths().",
        client="Render with {% comp \"name\" prop=value /%}; fragments keep the same contract.",
        template='{% comp "button" label="Save" /%}',
        checks=[
            "__import__('django_fusion.comp._init', fromlist=['components']).components.__class__.__name__ == 'ComponentRegistry'",
        ],
        pitfalls=("The registry is a process-global singleton — restore module-scoped state between tests (see tests/conftest.py).",),
    ),
]
