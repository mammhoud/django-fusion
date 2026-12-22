"""Recipe: server-rendered empty states."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="htmx.empty",
        title="Server-rendered empty states",
        capabilities=("empty", "ui"),
        why="An empty list is a designed state, not a blank table — render it server-side.",
        server="The list fragment renders an empty-state block (icon, copy, primary action) when the queryset is empty.",
        client="No client logic needed; the fragment swaps in as-is.",
        template="{% if not items %}{% include 'fusion/components/empty.html' %}{% endif %}",
        checks=["True"],
        pitfalls=("Keep the empty state inside the same fragment road so pagination swaps stay consistent.",),
    ),
]
