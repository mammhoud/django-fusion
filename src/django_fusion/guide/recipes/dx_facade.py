"""Recipe: the fusion facade surface."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="dx.facade",
        title="The fusion facade",
        capabilities=("dx", "facade"),
        why="One typed entry point (fusion.htmx / alpine / guide / doctor / settings) for the interactive runtime.",
        server="from django_fusion.dx.fusion import fusion — namespaces instantiate lazily on first access.",
        client="Builders are immutable and chainable: fusion.htmx.post('/x').target('#y').attrs",
        template="",
        checks=[
            "all(hasattr(fusion, ns) for ns in ('htmx', 'alpine', 'guide', 'doctor', 'settings'))",
            "'hx-post' in fusion.htmx.post('/x').attrs",
        ],
        pitfalls=("Builders are immutable — every chain returns a new object; never mutate .attrs in place.",),
    ),
]
