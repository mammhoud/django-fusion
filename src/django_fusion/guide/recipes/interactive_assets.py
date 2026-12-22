"""Recipe: combined HTMX + Alpine + bridge configuration."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="interactive.assets",
        title="Combined interactive runtime config",
        capabilities=("interactive", "htmx", "alpine"),
        why="One FUSION_INTERACTIVE settings block controls HTMX, Alpine, the bridge, and asset emission.",
        server="FUSION_INTERACTIVE = {...} in Django settings; the bootstrap script is emitted from it.",
        client="window.__FUSION_INTERACTIVE__ carries the resolved config to the bridge.",
        template="{% fusion_alpine_config %}{% htmx_config %}",
        checks=[
            "hasattr(fusion.settings.interactive(), 'htmx')",
            "hasattr(fusion.settings.interactive(), 'alpine')",
            "hasattr(fusion.settings.interactive(), 'bridge')",
        ],
        pitfalls=("CDN sources need integrity hashes in production; prefer the bundle road for CSP-strict sites.",),
    ),
]
