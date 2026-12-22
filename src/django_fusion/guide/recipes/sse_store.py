"""Recipe: Alpine store updates over SSE."""

from django_fusion.guide.recipe import Recipe

RECIPES = [
    Recipe(
        id="sse.store",
        title="Alpine store updates over SSE",
        capabilities=("sse", "alpine"),
        why="Push state (not HTML) into the Alpine store; components react wherever they are.",
        server="SSE view yields {'type': 'store', 'store': 'fusion', 'key': 'count', 'value': 3} events.",
        client="The bridge writes the event into $store.fusion; x-data expressions re-evaluate.",
        template="{% x_data count='0' %}<span x-text=\"$store.fusion.count\"></span>",
        checks=["'x-data' in fusion.alpine.data({'count': 0}).attrs"],
        pitfalls=("Stores are reactive mirrors, not truth — recompute derived values on the server.",),
    ),
]
